"""Load and validate probe suites and API settings."""

import re
from urllib.parse import urlparse

from .storage import FingerprintError, digest, read_json

PROTOCOLS = {"openai-chat", "openai-responses", "anthropic", "gemini"}


def load_suite(path):
    return validate_suite(read_json(path))


def validate_suite(value):
    if not isinstance(value, dict):
        raise FingerprintError("Suite must be a JSON object containing probes.")
    probes = value.get("probes")
    if not isinstance(probes, list) or not probes:
        raise FingerprintError("Suite needs at least one probe.")
    seen = set()
    for p in probes:
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not p["id"]:
            raise FingerprintError("Each probe needs a nonempty id.")
        if p["id"] in seen:
            raise FingerprintError(f"Duplicate probe: {p['id']}")
        seen.add(p["id"])
        options, count = p.get("options"), p.get("count")
        if (
            not isinstance(options, list)
            or len(options) < 2
            or not all(isinstance(v, str) and v for v in options)
            or len(set(options)) != len(options)
        ):
            raise FingerprintError(f"Probe {p['id']}: options must be distinct strings.")
        if type(count) is not int or not 1 <= count <= len(options):
            raise FingerprintError(f"Probe {p['id']}: count must be between1 and option count.")
        if not isinstance(p.get("prompt"), str) or not p["prompt"].strip():
            raise FingerprintError(f"Probe {p['id']}: missing prompt.")
    body = {k: v for k, v in value.items() if k != "sha256"}
    if value.get("sha256") not in (None, digest(body)):
        raise FingerprintError("Suite digest differs.")
    return {**body, "sha256": digest(body)}


def safe_model_name(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        raise FingerprintError(
            "Model name must be a safe local alias, e.g. my-model (wire model may include /)."
        )
    return name


def load_config(path):
    value = read_json(path)
    if value.get("protocol") not in PROTOCOLS:
        raise FingerprintError("Unsupported protocol: " + str(value.get("protocol")))
    endpoint = value.get("endpoint", "")
    if not isinstance(endpoint, str):
        raise FingerprintError("endpoint must be a URL string.")
    parsed = urlparse(endpoint)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.fragment
        or (parsed.query and not (value["protocol"] == "gemini" and parsed.query == "alt=sse"))
    ):
        raise FingerprintError(
            "Use a full API endpoint without credentials or query (only Gemini alt=sse is allowed)."
        )
    if not isinstance(value.get("model"), str) or not value["model"]:
        raise FingerprintError("API config needs an exact wire model id.")
    env = value.get("api_key_env", "MODEL_API_KEY")
    if not isinstance(env, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", env):
        raise FingerprintError("api_key_env must name an environment variable.")
    params = value.get("params", {})
    if not isinstance(params, dict):
        raise FingerprintError("params must be an object.")
    reserved = {"model", "messages", "input", "contents", "stream"}
    if reserved & params.keys():
        raise FingerprintError("Set model/stream at the config root; messages/input/contents are generated.")

    def credentials(obj):
        if isinstance(obj, dict):
            return any(
                k.lower()
                in {"api_key", "apikey", "authorization", "x-api-key", "x-goog-api-key", "access_token"}
                or credentials(v)
                for k, v in obj.items()
            )
        if isinstance(obj, list):
            return any(credentials(v) for v in obj)
        return False

    if credentials(value):
        raise FingerprintError("Keep secrets out of API configs; use api_key_env or --key-stdin.")
    headers = value.get("headers", {})
    if (
        not isinstance(headers, dict)
        or not all(isinstance(k, str) and isinstance(v, str) for k, v in headers.items())
        or any(k.lower() in {"host", "content-length", "transfer-encoding"} for k in headers)
    ):
        raise FingerprintError("Invalid custom headers.")
    if not isinstance(value.get("stream", False), bool):
        raise FingerprintError("stream must be true or false.")
    return {**value, "params": params, "headers": headers}


def public_config(config):
    """Everything needed to bind a run to one configuration, excluding the environment variable name."""
    return {k: v for k, v in config.items() if k != "api_key_env"}
