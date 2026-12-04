import copy

import pytest

from model_fingerprint.calibration import apply_head, calibrate, fit_beta, scale
from model_fingerprint.demo import synthetic_corpus
from model_fingerprint.evaluation import evaluate, probability_metrics
from model_fingerprint.model import Bank
from model_fingerprint.storage import FingerprintError, read_json, write_json


def test_training_scoring_roundtrip_and_unequal_reference_counts(tmp_path, suite, rows):
    bank = Bank.fit(rows, suite)
    answers = {p["id"]: "01 02 03" for p in suite["probes"]}
    prediction = bank.predict(answers)
    assert prediction["best_candidate"] == "demo-alpha"
    assert sum(prediction["probabilities"].values()) == pytest.approx(1.0)
    bank.save(tmp_path / "bank.json")
    assert Bank.load(tmp_path / "bank.json").predict(answers) == prediction
    with pytest.raises(FingerprintError):
        bank.predict({"toy": "01 02 03"})
    extra = synthetic_corpus(suite, "demo-beta", repeats=16)["samples"]
    unequal = Bank.fit([r for r in rows if r["model"] == "demo-alpha"] + extra, suite)
    assert unequal.metadata["samples_per_question"] == {"demo-alpha": 8, "demo-beta": 16}
    assert unequal.predict(answers)["best_candidate"] == "demo-alpha"
    tampered = read_json(tmp_path / "bank.json")
    tampered["models"] = []
    write_json(tmp_path / "tampered.json", tampered)
    with pytest.raises(FingerprintError, match="digest"):
        Bank.load(tmp_path / "tampered.json")


def test_evaluation_blocks_reference_leakage_and_reports_single_questions(suite, rows):
    bank = Bank.fit(rows, suite)
    with pytest.raises(FingerprintError, match="overlap"):
        evaluate(bank, rows)
    tests = [r for m in bank.models for r in synthetic_corpus(suite, m, dataset="test")["samples"]]
    report = evaluate(bank, tests)
    assert report["metrics"]["accuracy"] == 1.0
    assert len(report["single_question"]) == 2
    assert report["incomplete_episodes"] == []


def test_temperature_learns_overconfidence_and_preserves_order():
    rows = [{"truth": "a" if i < 6 else "b", "probabilities": {"a": 0.99, "b": 0.01}} for i in range(10)]
    beta = fit_beta(rows)
    assert 0 < beta < 1
    calibrated = [{**r, "probabilities": scale(r["probabilities"], beta)} for r in rows]
    assert calibrated[0]["probabilities"]["a"] == pytest.approx(0.6, abs=1e-5)
    assert probability_metrics(calibrated)["nll"] < probability_metrics(rows)["nll"]


def test_nested_calibration_has_no_outer_or_inner_leakage(suite, rows):
    bank = Bank.fit(rows, suite)
    head, report = calibrate(bank, rows)
    assert report["api_requests"] == 0 and len(report["audit"]) == 10
    all_ids = set(bank.metadata["sample_ids"])
    outer_held = []
    for item in report["audit"]:
        training = set(item["training_sample_ids"])
        held = set(item["held_sample_ids"])
        assert not training & held and training | held == all_ids
        for sid in training:
            assert report["virtual_slots"][sid] % 4 not in item["excluded_folds"]
        if len(item["excluded_folds"]) == 1:
            outer_held.extend(held)
    assert set(outer_held) == all_ids and len(outer_held) == len(all_ids)
    for fit in report["temperature_fits"]:
        assert all(
            int(identity.rsplit(":", 1)[1]) % 4 != fit["outer_fold"] for identity in fit["fit_episodes"]
        )
    assert head["gate_passed"]
    raw = bank.predict({p["id"]: "01 02 03" for p in suite["probes"]})
    calibrated = apply_head(bank, raw, head)
    assert calibrated["best_candidate"] == raw["best_candidate"]
    assert calibrated["raw_probabilities"] == raw["probabilities"]
    bad = copy.deepcopy(head)
    bad["bank_sha256"] = "wrong"
    with pytest.raises(FingerprintError):
        apply_head(bank, raw, bad)
    changed = copy.deepcopy(rows)
    changed[0]["ranking"] = [3, 2, 1]
    with pytest.raises(FingerprintError, match="records differ"):
        calibrate(bank, changed)
