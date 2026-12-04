import json

import httpx
import pytest

from model_fingerprint.api import ApiClient
from model_fingerprint.collection import collect, load_references
from model_fingerprint.storage import FingerprintError, read_json


def test_retries_http_and_format_errors_resumes_without_repeating_valid_slots(tmp_path, suite, config):
    calls = []
    replies = [
        httpx.Response(429, text="busy"),
        httpx.Response(200, json={"choices": [{"message": {"content": "01 01 03"}}]}),
        httpx.Response(200, json={"choices": [{"message": {"content": "Answer\n01 02 03"}}]}),
    ]

    def handler(request):
        calls.append(request)
        return (
            replies.pop(0)
            if replies
            else httpx.Response(200, json={"choices": [{"message": {"content": "01 02 03"}}]})
        )

    client = ApiClient(config, key="unit-test-credential", transport=httpx.MockTransport(handler))
    result = collect(
        client, suite, "model-a", tmp_path, repeats=2, workers=1, interval=0, retries=2, retry_base=0
    )
    assert result["complete"] and result["valid"] == 4
    assert len(calls) == 6
    journal = (tmp_path / "model-a.attempts.jsonl").read_text()
    assert "invalid_answer" in journal and "unit-test-credential" not in journal
    result = collect(client, suite, "model-a", tmp_path, repeats=2, workers=1, interval=0, resume=True)
    assert result["complete"] and len(calls) == 6
    assert len(load_references([tmp_path / "model-a.json"], suite)) == 4
    altered = {**suite, "sha256": "different"}
    with pytest.raises(FingerprintError, match="differs"):
        collect(client, altered, "model-a", tmp_path, resume=True)
    client.close()


def test_auth_errors_stop_new_requests_and_leave_resumable_partial_data(tmp_path, suite, config):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(401, text="no")

    client = ApiClient(config, key="unit-test-credential", transport=httpx.MockTransport(handler))
    result = collect(client, suite, "a", tmp_path, repeats=2, workers=1, interval=0, retry_base=0)
    assert not result["complete"] and len(calls) == 1
    assert read_json(tmp_path / "a.json")["samples"] == []
    client.close()


def test_model_alias_cannot_escape_output_dir(tmp_path, suite, config):
    client = ApiClient(config, key="unit-test-credential")
    with pytest.raises(FingerprintError):
        collect(client, suite, "../bad", tmp_path)
    assert not list(tmp_path.iterdir())
    client.close()


def test_duplicate_saved_slots_are_rejected(tmp_path, suite, config):
    reply = {"choices": [{"message": {"content": "01 02 03"}}]}
    client = ApiClient(
        config,
        key="unit-test-credential",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=reply)),
    )
    collect(client, suite, "a", tmp_path, repeats=1, interval=0)
    path = tmp_path / "a.json"
    document = read_json(path)
    document["samples"].append(document["samples"][0])
    path.write_text(json.dumps(document))
    with pytest.raises(FingerprintError, match="duplicate"):
        collect(client, suite, "a", tmp_path, repeats=1, resume=True)
    client.close()
