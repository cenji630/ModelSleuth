import json
from pathlib import Path

import httpx
import pytest

from model_fingerprint.api import ApiClient, RequestError
from model_fingerprint.calibration import apply_head, calibrate
from model_fingerprint.cli import main
from model_fingerprint.collection import collect, load_references
from model_fingerprint.config import load_config
from model_fingerprint.detection import detect
from model_fingerprint.model import Bank
from model_fingerprint.storage import FingerprintError, read_json, seal, write_json


def test_cli_public_example_offline_workflow(tmp_path, capsys):
    suite_path = Path(__file__).resolve().parents[1] / "examples" / "suite.json"
    assert len(read_json(suite_path)["probes"]) == 1
    output = tmp_path / "demo"
    assert main(["demo", "--suite", str(suite_path), "--output-dir", str(output)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "offline-synthetic"
    refs = [str(p) for p in sorted((output / "refs").glob("*.json"))]
    trained = tmp_path / "trained.json"
    assert main(["train", "--suite", str(suite_path), "--refs", *refs, "--output", str(trained)]) == 0
    bank = Bank.load(trained)
    answers = {p["id"]: " ".join(str(i) for i in range(1, p["count"] + 1)) for p in bank.suite["probes"]}
    write_json(tmp_path / "answers.json", answers)
    scored = tmp_path / "score.json"
    assert (
        main(
            [
                "score",
                "--bank",
                str(trained),
                "--answers",
                str(tmp_path / "answers.json"),
                "--output",
                str(scored),
            ]
        )
        == 0
    )
    assert read_json(scored)["best_candidate"] == "demo-alpha"
    report = tmp_path / "report.json"
    assert (
        main(
            [
                "evaluate",
                "--bank",
                str(trained),
                "--tests",
                str(output / "tests" / "*.json"),
                "--output",
                str(report),
            ]
        )
        == 0
    )
    assert read_json(report)["untested_labels"] == []
    # A friendly error, rather than a traceback or silent overwrite.
    assert main(["train", "--suite", str(suite_path), "--refs", *refs, "--output", str(trained)]) == 2
    assert "Output exists" in capsys.readouterr().err


def test_detection_incomplete_then_resume_and_offline_score(tmp_path, suite, rows, config):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503, text="temporary")
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "01 02 03"}, "finish_reason": "stop"}]}
        )

    client = ApiClient(config, key="unit-test-credential", transport=httpx.MockTransport(handler))
    bank = Bank.fit(rows, suite)
    try:
        first = detect(client, bank, tmp_path, workers=1, retries=0, interval=0)
        assert first["result"]["error"] == "incomplete_requests"
        assert first["collection"]["valid"] == 1
        second = detect(client, bank, tmp_path, workers=1, retries=0, interval=0, resume=True)
        assert second["collection"]["complete"] and len(calls) == 3
        assert second["result"] == bank.predict(read_json(tmp_path / "run.json")["answers"])
        with pytest.raises(FingerprintError, match="different bank, name or API"):
            detect(client, bank, tmp_path, name="changed", resume=True)
        assert len(calls) == 3
    finally:
        client.close()


@pytest.mark.parametrize("stream", [False, True])
def test_malformed_nested_response_is_a_retryable_request_error(config, stream):
    raw = {"choices": [None]}
    response = (
        httpx.Response(200, text="data: " + json.dumps(raw) + "\n\n")
        if stream
        else httpx.Response(200, json=raw)
    )
    client = ApiClient(
        {**config, "stream": stream},
        key="unit-test-credential",
        transport=httpx.MockTransport(lambda _: response),
    )
    try:
        with pytest.raises(RequestError) as error:
            client.generate("probe")
        assert error.value.retryable
    finally:
        client.close()


@pytest.mark.parametrize(
    "protocol,wire",
    [
        (
            "openai-chat",
            'data: {"choices":[{"delta":{"content":"01 02 03"},"finish_reason":"content_filter"}]}\n\n',
        ),
        (
            "gemini",
            'data: {"candidates":[{"content":{"parts":[{"text":"01 02 03"}]},"finishReason":"SAFETY"}]}\n\n',
        ),
        (
            "anthropic",
            'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"01 02 03"}}\n\ndata: [DONE]\n\n',
        ),
    ],
)
def test_blocked_or_wrong_protocol_completion_is_rejected(config, protocol, wire):
    client = ApiClient(
        {**config, "stream": True, "protocol": protocol},
        key="unit-test-credential",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text=wire)),
    )
    try:
        with pytest.raises(RequestError):
            client.generate("probe")
    finally:
        client.close()


def test_reference_identity_tamper_is_rejected_for_loading_and_resume(tmp_path, suite, config):
    reply = {"choices": [{"message": {"content": "01 02 03"}}]}
    client = ApiClient(
        config,
        key="unit-test-credential",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=reply)),
    )
    try:
        collect(client, suite, "a", tmp_path, repeats=1, interval=0)
        path = tmp_path / "a.json"
        value = read_json(path)
        value["samples"][0]["sample_id"] = "forged"
        write_json(path, value, overwrite=True)
        with pytest.raises(FingerprintError, match="sample ID"):
            load_references([path], suite)
        with pytest.raises(FingerprintError, match="saved reference slot"):
            collect(client, suite, "a", tmp_path, repeats=1, resume=True)
    finally:
        client.close()


def test_resealed_calibration_still_checks_bank_and_gate(suite, rows):
    bank = Bank.fit(rows, suite)
    head, _ = calibrate(bank, rows)
    answer = bank.predict({p["id"]: "01 02 03" for p in suite["probes"]})
    body = {k: v for k, v in head.items() if k != "sha256"}
    for changes in [{"bank_sha256": "other-bank"}, {"gate_passed": False}]:
        with pytest.raises(FingerprintError, match="does not match"):
            apply_head(bank, answer, seal({**body, **changes}))


@pytest.mark.parametrize(
    "changes",
    [
        {"endpoint": 12},
        {"api_key_env": []},
        {"params": {"api_key": "dummy"}},
        {"endpoint": "https://example.test/api?key=dummy"},
        {"params": {"model": "override"}},
    ],
)
def test_api_config_rejects_malformed_and_embedded_auth(tmp_path, config, changes):
    path = tmp_path / "config.json"
    write_json(path, {**config, **changes})
    with pytest.raises(FingerprintError):
        load_config(path)
