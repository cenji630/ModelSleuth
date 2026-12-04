"""Regularized Plackett–Luce fingerprints and independent-question probability averaging."""

from collections import Counter

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

from .config import validate_suite
from .extraction import extract_answer
from .storage import FingerprintError, digest, read_json, seal, unseal, write_json

ALGORITHM = "balanced-pl-independent-v1"


def fit_worth(rankings, size, prior, strength):
    orders = np.asarray(rankings, dtype=int) - 1
    counts = np.bincount(orders.ravel(), minlength=size).astype(float)
    available = np.ones((len(orders), orders.shape[1], size))
    for n, order in enumerate(orders):
        for step in range(len(order)):
            available[n, step, order[:step]] = 0

    def objective(theta):
        centered = theta - theta.max()
        worth = np.exp(centered)
        denom = np.einsum("nki,i->nk", available, worth)
        loss = -counts @ centered + np.log(denom).sum()
        gradient = -counts + worth * np.einsum("nki,nk->i", available, 1.0 / denom)
        loss += strength * (logsumexp(theta) - prior @ theta) + 0.005 * (theta @ theta)
        gradient += strength * (np.exp(theta - logsumexp(theta)) - prior) + 0.01 * theta
        return float(loss), gradient

    result = minimize(
        objective,
        np.log(prior),
        jac=True,
        method="L-BFGS-B",
        options={"maxiter": 400, "ftol": 1e-10, "gtol": 1e-6},
    )
    if not result.success or not np.isfinite(result.x).all():
        raise FingerprintError("Fingerprint optimization failed: " + str(result.message))
    return np.exp(result.x - logsumexp(result.x))


class Bank:
    def __init__(self, suite, models, worth, metadata):
        self.suite = suite
        self.models = models
        self.worth = worth
        self.metadata = metadata

    @classmethod
    def fit(cls, rows, suite, *, strength=16.0, minimum=2):
        suite = validate_suite(suite)
        if not np.isfinite(strength) or strength <= 0 or minimum < 1:
            raise FingerprintError("Prior strength must be positive; minimum samples must be at least1.")
        models = sorted({r["model"] for r in rows})
        probes = suite["probes"]
        if len({r["sample_id"] for r in rows}) != len(rows):
            raise FingerprintError("Duplicate reference sample IDs.")
        if len(models) < 2:
            raise FingerprintError("Train with at least two different model aliases.")
        counts = Counter((r["model"], r["probe_id"]) for r in rows)
        if set(counts) != {(m, p["id"]) for m in models for p in probes}:
            raise FingerprintError("Every model needs valid references for every probe.")
        for model in models:
            model_counts = {counts[model, p["id"]] for p in probes}
            if len(model_counts) != 1 or min(model_counts) < minimum:
                raise FingerprintError(f"{model}: every question needs the same count, at least{minimum}.")
            if len({digest(r.get("request")) for r in rows if r["model"] == model}) != 1:
                raise FingerprintError(f"{model}: reference request configurations must be identical.")
        worth = {}
        for probe in probes:
            pid = probe["id"]
            size = len(probe["options"])
            by_model = {}
            for model in models:
                rankings = [r["ranking"] for r in rows if r["model"] == model and r["probe_id"] == pid]
                for values in rankings:
                    if (
                        len(values) != probe["count"]
                        or len(set(values)) != len(values)
                        or any(type(v) is not int or not 1 <= v <= size for v in values)
                    ):
                        raise FingerprintError("Invalid reference ranking.")
                by_model[model] = rankings
            # Each model contributes one normalized histogram regardless of reference count.
            histograms = []
            for rankings in by_model.values():
                hist = np.bincount(np.asarray(rankings).ravel() - 1, minlength=size).astype(float) + 0.5
                histograms.append(hist / hist.sum())
            prior = np.mean(histograms, axis=0)
            worth[pid] = {m: fit_worth(by_model[m], size, prior, strength).tolist() for m in models}
        metadata = {
            "algorithm": ALGORITHM,
            "strength": strength,
            "samples_per_question": {m: counts[m, probes[0]["id"]] for m in models},
            "sample_ids": sorted(r["sample_id"] for r in rows),
            "reference_records_sha256": digest(sorted(rows, key=lambda r: r["sample_id"])),
            "request_by_model": {m: next(r["request"] for r in rows if r["model"] == m) for m in models},
            "prior": "Equal contribution per model; unequal model reference counts allowed.",
        }
        return cls(suite, models, worth, metadata)

    def document(self):
        return seal(
            {
                "algorithm": ALGORITHM,
                "suite": self.suite,
                "models": self.models,
                "worth": self.worth,
                "metadata": self.metadata,
            }
        )

    @property
    def sha256(self):
        return self.document()["sha256"]

    def save(self, path):
        write_json(path, self.document())

    @classmethod
    def load(cls, path):
        body = unseal(read_json(path), required=("suite", "models", "worth", "metadata", "algorithm"))
        if body.get("algorithm") != ALGORITHM:
            raise FingerprintError("Unsupported bank algorithm; rebuild with this version.")
        suite = validate_suite(body["suite"])
        models = body["models"]
        if (
            not isinstance(models, list)
            or len(models) < 2
            or len(set(models)) != len(models)
            or set(body["worth"]) != {p["id"] for p in suite["probes"]}
        ):
            raise FingerprintError("Invalid bank candidate/probe layout.")
        for p in suite["probes"]:
            if set(body["worth"][p["id"]]) != set(models):
                raise FingerprintError("Bank is missing model fingerprints.")
            for model in models:
                vector = np.asarray(body["worth"][p["id"]][model])
                if (
                    vector.shape != (len(p["options"]),)
                    or not np.isfinite(vector).all()
                    or (vector <= 0).any()
                    or not np.isclose(vector.sum(), 1.0)
                ):
                    raise FingerprintError("Invalid fingerprint vector.")
        return cls(suite, models, body["worth"], body["metadata"])

    def predict(self, answers):
        expected = {p["id"] for p in self.suite["probes"]}
        if not isinstance(answers, dict) or set(answers) != expected:
            raise FingerprintError("Detection requires exactly one answer for every bank probe.")
        question_probabilities = {}
        normalized = {}
        for probe in self.suite["probes"]:
            pid = probe["id"]
            answer = extract_answer(answers[pid], probe)
            normalized[pid] = {"ranking": list(answer.indices), "extraction": answer.method}
            scores = []
            for model in self.models:
                w = np.asarray(self.worth[pid][model])
                remaining = float(w.sum())
                score = 0.0
                for option in answer.indices:
                    choice = option - 1
                    score += np.log(w[choice]) - np.log(max(remaining, 1e-300))
                    remaining -= w[choice]
                scores.append(score)
            probs = np.exp(np.asarray(scores) - logsumexp(scores))
            question_probabilities[pid] = dict(zip(self.models, probs.tolist()))
        mean = {m: float(np.mean([q[m] for q in question_probabilities.values()])) for m in self.models}
        ranked = dict(sorted(mean.items(), key=lambda item: -item[1]))
        return {
            "best_candidate": next(iter(ranked)),
            "probabilities": ranked,
            "question_probabilities": question_probabilities,
            "extracted_answers": normalized,
            "questions": len(expected),
            "scope": "closed-set matching; not independently verified identity probabilities",
        }
