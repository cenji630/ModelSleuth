"""Nested reference-only temperature calibration; no changes to candidate ordering."""

import itertools

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import logsumexp

from .evaluation import probability_metrics
from .model import ALGORITHM, Bank
from .storage import FingerprintError, digest, read_json, seal, unseal

CALIBRATION_METHOD = "final-probability-power-nested-v1"


def scale(probabilities, beta):
    values = np.asarray(list(probabilities.values()), dtype=float)
    if (
        not np.isfinite(beta)
        or beta <= 0
        or not np.isfinite(values).all()
        or (values < 0).any()
        or not np.isclose(values.sum(), 1.0)
    ):
        raise FingerprintError("Calibration requires valid normalized probabilities and positive beta.")
    logits = beta * np.log(np.maximum(values, 1e-300))
    probs = np.exp(logits - logsumexp(logits))
    return dict(zip(probabilities, probs.tolist()))


def fit_beta(rows):
    if not rows:
        raise FingerprintError("No held-out predictions for temperature fitting.")
    models = sorted(rows[0]["probabilities"])
    logs = np.log(np.maximum([[r["probabilities"][m] for m in models] for r in rows], 1e-300))
    truth = np.asarray([models.index(r["truth"]) for r in rows])

    def objective(log_beta):
        logits = np.exp(log_beta) * logs
        return float(np.mean(logsumexp(logits, axis=1) - logits[np.arange(len(truth)), truth]))

    result = minimize_scalar(objective, bounds=(np.log(0.05), np.log(20)), method="bounded")
    if not result.success:
        raise FingerprintError("Temperature optimization failed.")
    return float(np.exp(result.x))


def apply_head(bank, result, head):
    body = unseal(head, required=("bank_sha256", "method", "algorithm", "gate_passed", "beta", "scope"))
    if (
        body.get("bank_sha256") != bank.sha256
        or body.get("method") != CALIBRATION_METHOD
        or body.get("algorithm") != ALGORITHM
        or not body.get("gate_passed")
    ):
        raise FingerprintError("Calibration does not match this bank or failed nested validation.")
    if set(result["probabilities"]) != set(bank.models):
        raise FingerprintError("Calibration candidates differ.")
    calibrated = scale(result["probabilities"], body["beta"])
    if max(calibrated, key=calibrated.get) != result["best_candidate"]:
        raise FingerprintError("Numerical calibration changed the winner.")
    return {
        **result,
        "raw_probabilities": result["probabilities"],
        "probabilities": calibrated,
        "confidence": {
            "status": "reference_calibrated",
            "scope": body["scope"],
            "beta": body["beta"],
            "calibration_sha256": head["sha256"],
        },
    }


def load_head(path, bank):
    head = read_json(path)
    apply_head(
        bank,
        {"probabilities": {m: 1 / len(bank.models) for m in bank.models}, "best_candidate": bank.models[0]},
        head,
    )
    return head


def calibrate(bank, rows, *, folds=4, progress=None):
    if (
        type(folds) is not int
        or not 3 <= folds <= 8
        or len({r["sample_id"] for r in rows}) != len(rows)
        or set(r["sample_id"] for r in rows) != set(bank.metadata["sample_ids"])
    ):
        raise FingerprintError("Use the bank's exact references and3..8 folds.")
    if digest(sorted(rows, key=lambda r: r["sample_id"])) != bank.metadata["reference_records_sha256"]:
        raise FingerprintError("Calibration reference records differ from the fitted bank.")
    cells = {(m, p["id"]): [] for m in bank.models for p in bank.suite["probes"]}
    for row in rows:
        cells[row["model"], row["probe_id"]].append(row)
    for model in bank.models:
        counts = {len(v) for (m, _), v in cells.items() if m == model}
        if len(counts) != 1 or min(counts) < 2 * folds:
            raise FingerprintError(
                f"{model}: calibration needs equal per-question counts, at least{2 * folds}."
            )
    virtual = {}
    for cell in cells.values():
        ordered = sorted(cell, key=lambda r: (r["repeat"], r["sample_id"]))
        for slot, row in enumerate(ordered):
            virtual[row["sample_id"]] = slot
    cache = {}
    audit = []

    def score(excluded):
        key = tuple(sorted(excluded))
        if key in cache:
            return cache[key]
        train = [r for r in rows if virtual[r["sample_id"]] % folds not in key]
        held = [r for r in rows if virtual[r["sample_id"]] % folds in key]
        estimator = Bank.fit(train, bank.suite, strength=bank.metadata["strength"], minimum=1)
        grouped = {}
        for row in held:
            grouped.setdefault((row["model"], virtual[row["sample_id"]]), {})[row["probe_id"]] = row[
                "raw_content"
            ]
        predictions = []
        for (model, slot), answers in sorted(grouped.items()):
            predictions.append(
                {
                    "truth": model,
                    "virtual_slot": slot,
                    "fold": slot % folds,
                    "probabilities": estimator.predict(answers)["probabilities"],
                }
            )
        audit.append(
            {
                "excluded_folds": list(key),
                "training_sample_ids": sorted(r["sample_id"] for r in train),
                "held_sample_ids": sorted(r["sample_id"] for r in held),
            }
        )
        cache[key] = predictions
        if progress:
            progress({"ranker_fits": len(audit), "excluded_folds": list(key)})
        return predictions

    outer = {i: score([i]) for i in range(folds)}
    for pair in itertools.combinations(range(folds), 2):
        score(pair)
    nested = []
    temperatures = []
    for i in range(folds):
        inner = [r for j in range(folds) if j != i for r in score([i, j]) if r["fold"] == j]
        beta = fit_beta(inner)
        temperatures.append(
            {
                "outer_fold": i,
                "beta": beta,
                "fit_episodes": [f"{r['truth']}:{r['virtual_slot']}" for r in inner],
            }
        )
        nested.extend(
            {**r, "raw_probabilities": r["probabilities"], "probabilities": scale(r["probabilities"], beta)}
            for r in outer[i]
        )
    raw = [r for values in outer.values() for r in values]
    beta = fit_beta(raw)
    raw_metrics = probability_metrics(raw)
    nested_metrics = probability_metrics(nested)
    passed = nested_metrics["nll"] < raw_metrics["nll"] and nested_metrics["brier"] <= raw_metrics["brier"]
    head = seal(
        {
            "method": CALIBRATION_METHOD,
            "algorithm": ALGORITHM,
            "bank_sha256": bank.sha256,
            "beta": beta,
            "gate_passed": passed,
            "reference_ids_sha256": digest(sorted(virtual)),
            "gate": "nested NLL improves and multiclass Brier does not worsen",
            "scope": "Reference-only closed-set calibration; not verified real-world correctness probability.",
        }
    )
    report = {
        "head": head,
        "raw": raw_metrics,
        "nested": nested_metrics,
        "audit": audit,
        "temperature_fits": temperatures,
        "virtual_slots": virtual,
        "rows": nested,
        "api_requests": 0,
        "limitations": [
            "Virtual multi-question episodes are assembled from independently sampled per-question references.",
            "Inner/outer rankers have fewer references than the final bank; folds have overlapping training data.",
            "No environment/provider holdout; no unknown-model probability or anti-routing guarantee.",
            "Few errors cannot validate very high confidence. More independent calibration/validation data is needed.",
        ],
    }
    return head, report
