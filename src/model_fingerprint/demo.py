"""Offline synthetic walkthrough. Fake profiles are generated locally, never shipped as a bank."""

from .calibration import calibrate
from .collection import load_references
from .config import load_suite
from .evaluation import evaluate
from .model import Bank
from .storage import digest, write_json


def synthetic_corpus(suite, model, *, dataset="reference", repeats=8):
    config = {"protocol": "synthetic", "model": model, "endpoint": "offline://demo"}
    samples = []
    for probe in suite["probes"]:
        for rep in range(repeats):
            start = 0 if model == "demo-alpha" else len(probe["options"]) - probe["count"]
            ranking = list(range(start + 1, start + probe["count"] + 1))
            if rep % 2 and len(ranking) > 1:
                ranking[0], ranking[1] = ranking[1], ranking[0]
            raw = " ".join(f"{v:02d}" for v in ranking)
            identity = {
                "model": model,
                "probe_id": probe["id"],
                "repeat": rep,
                "suite_sha256": suite["sha256"],
                "request": config,
                "dataset": dataset,
            }
            samples.append(
                {
                    **identity,
                    "sample_id": digest(identity),
                    "raw_content": raw,
                    "ranking": ranking,
                    "extraction": "synthetic",
                    "seconds": 0.0,
                }
            )
    return {
        "suite_sha256": suite["sha256"],
        "model": model,
        "request": config,
        "dataset": dataset,
        "samples": samples,
        "target_per_question": repeats,
    }


def run_demo(suite_path, output_dir):
    from pathlib import Path

    root = Path(output_dir)
    if root.exists():
        from .storage import FingerprintError

        raise FingerprintError("Demo output already exists; choose a new directory.")
    suite = load_suite(suite_path)
    sources = []
    tests = []
    for model in ["demo-alpha", "demo-beta"]:
        source = root / "refs" / f"{model}.json"
        test = root / "tests" / f"{model}.json"
        write_json(source, synthetic_corpus(suite, model))
        write_json(test, synthetic_corpus(suite, model, dataset="test"))
        sources.append(source)
        tests.append(test)
    rows = load_references(sources, suite)
    bank = Bank.fit(rows, suite)
    bank.save(root / "bank.json")
    result = evaluate(bank, load_references(tests, suite))
    write_json(root / "evaluation.json", result)
    head, report = calibrate(bank, rows)
    write_json(root / "calibration.json", head)
    write_json(root / "calibration-report.json", report)
    return {
        "mode": "offline-synthetic",
        "output": str(root),
        "metrics": result["metrics"],
        "calibration_gate": head["gate_passed"],
        "note": "Synthetic plumbing check only; not a real-model benchmark.",
    }
