"""Independent test evaluation and single-probe diagnostics; no fitting on test labels."""

from collections import Counter

import numpy as np

from .storage import FingerprintError


def probability_metrics(rows):
    if not rows:
        raise FingerprintError("No complete labeled predictions to evaluate.")
    nll = []
    brier = []
    hits = []
    confidence = []
    for row in rows:
        p = row["probabilities"]
        truth = row["truth"]
        if truth not in p:
            raise FingerprintError("Evaluation truth is outside the candidate set: " + truth)
        best = max(p, key=p.get)
        hits.append(best == truth)
        confidence.append(p[best])
        nll.append(-np.log(max(p[truth], 1e-300)))
        brier.append(sum((value - float(m == truth)) ** 2 for m, value in p.items()))
    bins = []
    for i in range(10):
        ix = [j for j, p in enumerate(confidence) if min(9, int(p * 10)) == i]
        if ix:
            bins.append(
                {
                    "lower": i / 10,
                    "count": len(ix),
                    "mean_confidence": float(np.mean([confidence[j] for j in ix])),
                    "accuracy": float(np.mean([hits[j] for j in ix])),
                }
            )
    return {
        "episodes": len(rows),
        "correct": int(sum(hits)),
        "accuracy": float(np.mean(hits)),
        "nll": float(np.mean(nll)),
        "brier": float(np.mean(brier)),
        "mean_top_probability": float(np.mean(confidence)),
        "ece10": sum(b["count"] * abs(b["mean_confidence"] - b["accuracy"]) for b in bins) / len(rows),
        "reliability_bins": bins,
    }


def make_episodes(rows, suite):
    expected = {p["id"] for p in suite["probes"]}
    grouped = {}
    for row in rows:
        group = grouped.setdefault((row["model"], row["repeat"]), {})
        if row["probe_id"] in group:
            raise FingerprintError("Duplicate answer in evaluation episode.")
        group[row["probe_id"]] = row
    complete = []
    incomplete = []
    for (model, repeat), by_probe in sorted(grouped.items()):
        if set(by_probe) != expected:
            incomplete.append(
                {"truth": model, "repeat": repeat, "missing": sorted(expected - by_probe.keys())}
            )
        else:
            complete.append(
                {
                    "truth": model,
                    "repeat": repeat,
                    "answers": {p: r["raw_content"] for p, r in by_probe.items()},
                }
            )
    return complete, incomplete


def evaluate(bank, rows, *, head=None):
    from .calibration import apply_head

    training_ids = set(bank.metadata["sample_ids"])
    if training_ids & {r["sample_id"] for r in rows}:
        raise FingerprintError("Test answers overlap bank references. Use a separate collection --dataset.")
    if set(r["model"] for r in rows) - set(bank.models):
        raise FingerprintError("Test labels must be enrolled in the bank.")
    episodes, incomplete = make_episodes(rows, bank.suite)
    predictions = []
    per_probe = {p["id"]: [] for p in bank.suite["probes"]}
    for e in episodes:
        result = bank.predict(e["answers"])
        if head is not None:
            result = apply_head(bank, result, head)
        predictions.append({**e, **result})
        for pid, probs in result["question_probabilities"].items():
            per_probe[pid].append({"truth": e["truth"], "probabilities": probs})
    metrics = probability_metrics(predictions)
    confusion = Counter((r["truth"], r["best_candidate"]) for r in predictions)
    return {
        "bank_sha256": bank.sha256,
        "metrics": metrics,
        "single_question": {p: probability_metrics(v) for p, v in per_probe.items()},
        "confusion": [{"truth": t, "prediction": p, "count": n} for (t, p), n in sorted(confusion.items())],
        "tested_labels": sorted({r["model"] for r in rows}),
        "untested_labels": sorted(set(bank.models) - {r["model"] for r in rows}),
        "incomplete_episodes": incomplete,
        "accuracy_including_incomplete": metrics["correct"] / (len(predictions) + len(incomplete)),
        "rows": predictions,
        "scope": "Accuracy only for supplied test labels; independent sampling is the caller's responsibility.",
    }
