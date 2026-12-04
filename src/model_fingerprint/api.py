"""Explicit HTTP adapters, including SSE. No provider fallback or hidden parameter rewriting."""

import json
import math
import os
import time
from dataclasses import dataclass

import httpx

from .storage import FingerprintError


@dataclass
class RequestError(Exception):
    message: str
    retryable: bool = False
    status: int | None = None
    retry_after: float = 0

    def __str__(self):
        return self.message


def _text(blocks):
    if isinstance(blocks, str):
        return blocks
    if not isinstance(blocks, list):
        return ""
    return "".join(
        b.get("text", "")
        for b in blocks
        if isinstance(b, dict) and b.get("type") in {"text", "output_text"} and isinstance(b.get("text"), str)
    )


def normalize_response(protocol, value):
    if not isinstance(value, dict) or value.get("error"):
        raise RequestError(
            "API returned an error object: "
            + str(value.get("error") if isinstance(value, dict) else value)[:500]
        )
    finish = None
    if protocol == "openai-chat":
        choices = value.get("choices") or []
        if not choices:
            raise RequestError("No completion choices returned.", True)
        first = choices[0]
        content = _text(first.get("message", {}).get("content"))
        finish = first.get("finish_reason")
    elif protocol == "openai-responses":
        content = "".join(
            _text(item.get("content"))
            for item in value.get("output", [])
            if item.get("type") == "message" and item.get("role") == "assistant"
        )
        finish = value.get("status")
    elif protocol == "anthropic":
        content = _text(value.get("content"))
        finish = value.get("stop_reason")
    else:
        candidates = value.get("candidates") or []
        if not candidates:
            raise RequestError("No Gemini candidates returned (possibly blocked).", True)
        first = candidates[0]
        content = "".join(
            b.get("text", "")
            for b in first.get("content", {}).get("parts", [])
            if isinstance(b.get("text"), str) and not b.get("thought")
        )
        finish = first.get("finishReason")
    if finish in {
        "length",
        "max_tokens",
        "MAX_TOKENS",
        "incomplete",
        "failed",
        "cancelled",
        "content_filter",
        "SAFETY",
        "RECITATION",
        "BLOCKLIST",
        "PROHIBITED_CONTENT",
        "SPII",
        "MALFORMED_FUNCTION_CALL",
        "refusal",
        "pause_turn",
        "tool_calls",
        "tool_use",
    }:
        raise RequestError(f"Incomplete generation ({finish}); adjust token budget/reasoning in your config.")
    if not content.strip():
        raise RequestError("API returned no final text (reasoning/tool calls are not an answer).", True)
    return {
        "content": content,
        "finish_reason": finish,
        "usage": value.get("usage", value.get("usageMetadata")),
        "reported_model": value.get("model", value.get("modelVersion")),
        "response_id": value.get("id"),
    }


def _events(response):
    data = []
    for line in response.iter_lines():
        if len(line) > 4_000_000:
            raise RequestError("Oversized streaming event.")
        if not line:
            if data:
                yield "\n".join(data)
                data = []
        elif line.startswith("data:"):
            data.append(line[5:].lstrip())
    if data:
        yield "\n".join(data)


def read_stream(response, protocol):
    chunks = []
    usage = None
    finish = None
    model = None
    ident = None
    complete = False
    for data in _events(response):
        if data == "[DONE]":
            if protocol == "openai-chat":
                complete = True
            continue
        try:
            value = json.loads(data)
        except json.JSONDecodeError as exc:
            raise RequestError("Invalid JSON in API event stream.", True) from exc
        if not isinstance(value, dict):
            raise RequestError("Unexpected streaming event.", True)
        event = value.get("type")
        if value.get("error") or event in {"error", "response.failed", "response.incomplete"}:
            raise RequestError(
                "Streaming API reported failure: " + str(value.get("error", event))[:500], True
            )
        ident = value.get("id", ident)
        model = value.get("model", value.get("modelVersion", model))
        usage = value.get("usage", value.get("usageMetadata", usage))
        if protocol == "openai-chat":
            for c in value.get("choices", []):
                if c.get("index", 0) != 0:
                    continue
                part = c.get("delta", {}).get("content")
                if isinstance(part, str):
                    chunks.append(part)
                if c.get("finish_reason"):
                    finish = c["finish_reason"]
                    complete = True
        elif protocol == "openai-responses":
            if event == "response.output_text.delta":
                chunks.append(value.get("delta", ""))
            elif event == "response.completed":
                complete = True
                finish = "completed"
                final = value.get("response", {})
                usage = final.get("usage", usage)
                ident = final.get("id", ident)
                model = final.get("model", model)
                if final.get("status") in {"incomplete", "failed", "cancelled"}:
                    raise RequestError("Responses stream completed with a failed or incomplete status.")
                if not chunks and final.get("output"):
                    chunks.append(normalize_response(protocol, final)["content"])
        elif protocol == "anthropic":
            if event == "message_start":
                msg = value.get("message", {})
                ident = msg.get("id")
                model = msg.get("model")
                usage = msg.get("usage")
            elif event == "content_block_delta" and value.get("delta", {}).get("type") == "text_delta":
                chunks.append(value["delta"].get("text", ""))
            elif event == "message_delta":
                finish = value.get("delta", {}).get("stop_reason", finish)
                usage = {**(usage or {}), **value.get("usage", {})}
            elif event == "message_stop":
                complete = True
        else:
            for c in value.get("candidates", []):
                if c.get("index", 0) != 0:
                    continue
                chunks.extend(
                    p["text"]
                    for p in c.get("content", {}).get("parts", [])
                    if isinstance(p.get("text"), str) and not p.get("thought")
                )
                if c.get("finishReason"):
                    finish = c["finishReason"]
                    complete = True
        if sum(len(p) for p in chunks) > 4_000_000:
            raise RequestError("Response exceeded text size limit.")
    if not complete or not "".join(chunks).strip():
        raise RequestError("Stream ended without a complete final text answer.", True)
    if finish in {
        "length",
        "max_tokens",
        "MAX_TOKENS",
        "content_filter",
        "SAFETY",
        "RECITATION",
        "BLOCKLIST",
        "PROHIBITED_CONTENT",
        "SPII",
        "MALFORMED_FUNCTION_CALL",
        "refusal",
        "pause_turn",
        "tool_calls",
        "tool_use",
    }:
        raise RequestError(f"Streaming answer was truncated or blocked ({finish}); check your config.")
    return {
        "content": "".join(chunks),
        "finish_reason": finish,
        "usage": usage,
        "response_id": ident,
        "reported_model": model,
    }


class ApiClient:
    def __init__(self, config, *, key=None, timeout=180, transport=None):
        self.config = config
        self.key = key if key is not None else os.environ.get(config.get("api_key_env", "MODEL_API_KEY"), "")
        if not self.key:
            raise FingerprintError(
                "Missing API key. Set the configured environment variable or use --key-stdin."
            )
        if not math.isfinite(timeout) or timeout <= 0:
            raise FingerprintError("timeout must be positive.")
        self.client = httpx.Client(timeout=timeout, follow_redirects=False, transport=transport)

    def close(self):
        self.client.close()

    def redact(self, value):
        if isinstance(value, str):
            return value.replace(self.key, "[REDACTED]")
        if isinstance(value, dict):
            return {self.redact(k): self.redact(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.redact(v) for v in value]
        return value

    def generate(self, prompt):
        config = self.config
        protocol = config["protocol"]
        params = {k: v for k, v in config.get("params", {}).items() if v is not None}
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if config.get("stream") else "application/json",
            **config.get("headers", {}),
        }
        # User headers cannot override credentials resolved at runtime.
        headers = {
            k: v
            for k, v in headers.items()
            if k.lower() not in {"authorization", "x-api-key", "x-goog-api-key"}
        }
        if protocol == "gemini":
            headers["x-goog-api-key"] = self.key
            payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], **params}
        else:
            if protocol == "anthropic":
                headers["x-api-key"] = self.key
                if not any(k.lower() == "anthropic-version" for k in headers):
                    headers["anthropic-version"] = "2023-06-01"
            else:
                headers["Authorization"] = f"Bearer {self.key}"
            field = "input" if protocol == "openai-responses" else "messages"
            payload = {
                "model": config["model"],
                field: [{"role": "user", "content": prompt}],
                **params,
                "stream": config.get("stream", False),
            }
        started = time.monotonic()
        try:
            with self.client.stream("POST", config["endpoint"], headers=headers, json=payload) as response:
                if response.status_code >= 300:
                    raw = response.read()[:3000].decode(errors="replace")
                    try:
                        delay = min(60.0, max(0.0, float(response.headers.get("retry-after", "0"))))
                    except ValueError:
                        delay = 0.0
                    raise RequestError(
                        f"HTTP {response.status_code}: {raw}",
                        response.status_code in {408, 409, 429} or response.status_code >= 500,
                        response.status_code,
                        delay,
                    )
                if config.get("stream"):
                    try:
                        result = read_stream(response, protocol)
                    except (KeyError, TypeError, IndexError, AttributeError) as exc:
                        raise RequestError("Invalid or incompatible streaming response.", True) from exc
                else:
                    raw = response.read()
                    if len(raw) > 16_000_000:
                        raise RequestError("Response exceeded JSON size limit.")
                    try:
                        result = normalize_response(protocol, json.loads(raw))
                    except (json.JSONDecodeError, KeyError, TypeError, IndexError, AttributeError) as exc:
                        raise RequestError("Invalid or incompatible JSON response.", True) from exc
        except httpx.TransportError as exc:
            raise RequestError(str(exc).replace(self.key, "[REDACTED]"), True) from exc
        except RequestError as exc:
            exc.message = exc.message.replace(self.key, "[REDACTED]")
            raise
        return self.redact({**result, "seconds": round(time.monotonic() - started, 3)})
