import json

import httpx
import pytest

from model_fingerprint.api import ApiClient, RequestError

SECRET = "unit-test-credential"


@pytest.mark.parametrize(
    "protocol,reply",
    [
        ("openai-chat", {"choices": [{"message": {"content": "01 02 03"}, "finish_reason": "stop"}]}),
        (
            "openai-responses",
            {
                "status": "completed",
                "output": [
                    {"type": "reasoning", "content": []},
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": "01 02 03"}],
                    },
                ],
            },
        ),
        (
            "anthropic",
            {
                "content": [{"type": "thinking", "thinking": "hidden"}, {"type": "text", "text": "01 02 03"}],
                "stop_reason": "end_turn",
            },
        ),
        (
            "gemini",
            {
                "candidates": [
                    {
                        "content": {"parts": [{"text": "hidden", "thought": True}, {"text": "01 02 03"}]},
                        "finishReason": "STOP",
                    }
                ]
            },
        ),
    ],
)
def test_protocol_wire_format_and_final_text(config, protocol, reply):
    def handler(request):
        body = json.loads(request.content)
        assert SECRET not in request.url.query.decode()
        if protocol == "gemini":
            assert request.headers["x-goog-api-key"] == SECRET
            assert body["contents"][0]["parts"][0]["text"] == "probe"
        else:
            assert body["model"] == "wire/model"
            field = "input" if protocol == "openai-responses" else "messages"
            assert body[field][0]["content"] == "probe"
            assert (
                request.headers["x-api-key"] == SECRET
                if protocol == "anthropic"
                else request.headers["authorization"] == "Bearer " + SECRET
            )
        return httpx.Response(200, json=reply)

    client = ApiClient({**config, "protocol": protocol}, key=SECRET, transport=httpx.MockTransport(handler))
    try:
        assert client.generate("probe")["content"] == "01 02 03"
    finally:
        client.close()


STREAMS = {
    "openai-chat": [
        {"choices": [{"index": 0, "delta": {"reasoning_content": "ignore"}}]},
        {"choices": [{"index": 0, "delta": {"content": "01 02 "}}]},
        {"choices": [{"index": 0, "delta": {"content": "03"}, "finish_reason": "stop"}]},
        "[DONE]",
    ],
    "openai-responses": [
        {"type": "response.reasoning_summary_text.delta", "delta": "ignore"},
        {"type": "response.output_text.delta", "delta": "01 02 03"},
        {"type": "response.completed", "response": {"id": "id", "usage": {"output_tokens": 3}}},
    ],
    "anthropic": [
        {"type": "message_start", "message": {"id": "id", "usage": {"input_tokens": 4}}},
        {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "ignore"}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "01 02 03"}},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 3}},
        {"type": "message_stop"},
    ],
    "gemini": [
        {"candidates": [{"content": {"parts": [{"text": "ignore", "thought": True}]}}]},
        {"candidates": [{"content": {"parts": [{"text": "01 02 03"}]}, "finishReason": "STOP"}]},
    ],
}


@pytest.mark.parametrize("protocol", list(STREAMS))
def test_sse_protocols_filter_reasoning_and_require_completion(config, protocol):
    wire = "".join(
        "data: " + (v if isinstance(v, str) else json.dumps(v)) + "\n\n" for v in STREAMS[protocol]
    )
    client = ApiClient(
        {**config, "protocol": protocol, "stream": True},
        key=SECRET,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text=wire)),
    )
    try:
        assert client.generate("probe")["content"] == "01 02 03"
    finally:
        client.close()


def test_error_redaction_no_automatic_redirect_and_retry_metadata(config):
    client = ApiClient(
        config,
        key=SECRET,
        transport=httpx.MockTransport(
            lambda _: httpx.Response(429, text="Echo " + SECRET, headers={"Retry-After": "2"})
        ),
    )
    with pytest.raises(RequestError) as error:
        client.generate("probe")
    assert error.value.retryable and error.value.retry_after == 2
    assert SECRET not in str(error.value)
    client.close()


@pytest.mark.parametrize(
    "reply",
    [
        {"choices": []},
        {"choices": [{"message": {"content": None}}]},
        {"choices": [{"message": {"content": "01 02 03"}, "finish_reason": "length"}]},
    ],
)
def test_missing_and_truncated_text_is_not_accepted(config, reply):
    client = ApiClient(
        config, key=SECRET, transport=httpx.MockTransport(lambda _: httpx.Response(200, json=reply))
    )
    with pytest.raises(RequestError):
        client.generate("probe")
    client.close()


def test_incomplete_stream_and_transport_timeout(config):
    client = ApiClient(
        {**config, "stream": True},
        key=SECRET,
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, text='data: {"choices":[{"delta":{"content":"01 02 03"}}]}\n\n')
        ),
    )
    with pytest.raises(RequestError, match="without a complete"):
        client.generate("probe")
    client.close()

    def timeout(request):
        raise httpx.ReadTimeout("timeout", request=request)

    client = ApiClient(config, key=SECRET, transport=httpx.MockTransport(timeout))
    with pytest.raises(RequestError) as error:
        client.generate("probe")
    assert error.value.retryable
    client.close()
