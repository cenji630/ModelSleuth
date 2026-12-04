"""Durable collection, bounded retries, shared pacing and resumable per-model references."""

import datetime as dt
import json
import math
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .api import RequestError
from .config import public_config, safe_model_name
from .extraction import extract_answer
from .storage import FingerprintError, digest, job_lock, read_json, write_json


class Pacer:
    def __init__(self, interval):
        self.interval = interval
        self.last = None
        self.lock = threading.Lock()

    def wait(self):
        with self.lock:
            if self.last is not None:
                time.sleep(max(0.0, self.interval - (time.monotonic() - self.last)))
            self.last = time.monotonic()


def collect(
    client,
    suite,
    name,
    output_dir,
    *,
    repeats=8,
    workers=3,
    retries=2,
    interval=1.0,
    resume=False,
    retry_base=1.0,
    progress=None,
    dataset="reference",
):
    safe_model_name(name)
    if (
        type(repeats) is not int
        or repeats < 1
        or type(workers) is not int
        or not 1 <= workers <= 32
        or type(retries) is not int
        or retries < 0
        or not math.isfinite(interval)
        or interval < 0
        or not math.isfinite(retry_base)
        or retry_base < 0
        or not isinstance(dataset, str)
        or not dataset
    ):
        raise FingerprintError("Invalid repeat count, workers, retries or pacing interval.")
    root = Path(output_dir)
    target = root / f"{name}.json"
    probes = {p["id"]: p for p in suite["probes"]}
    config = public_config(client.config)
    identity = {"suite_sha256": suite["sha256"], "model": name, "request": config, "dataset": dataset}
    corpus = {**identity, "target_per_question": repeats, "samples": []}
    pacer = Pacer(interval)
    mutex = threading.Lock()
    fatal = threading.Event()
    failures = []
    with job_lock(root / f".{name}.lock"):
        if target.exists():
            if not resume:
                raise FingerprintError(
                    f"Reference exists: {target}; use --resume with the identical configuration."
                )
            corpus = read_json(target)
            if any(corpus.get(k) != v for k, v in identity.items()):
                raise FingerprintError(
                    "Resume configuration/suite/model differs. Use a new output directory."
                )
            if repeats < corpus.get("target_per_question", 0):
                raise FingerprintError("Cannot reduce reference target while resuming.")
            corpus["target_per_question"] = repeats
        if not isinstance(corpus.get("samples"), list):
            raise FingerprintError("Reference samples must be an array.")
        seen = set()
        for row in corpus.get("samples", []):
            if not isinstance(row, dict):
                raise FingerprintError("Reference sample must be an object.")
            slot = (row.get("probe_id"), row.get("repeat"))
            if (
                slot in seen
                or slot[0] not in probes
                or type(slot[1]) is not int
                or not 0 <= slot[1] < repeats
                or row.get("model") != name
                or row.get("request") != config
                or row.get("suite_sha256") != suite["sha256"]
                or row.get("sample_id") != digest({**identity, "probe_id": slot[0], "repeat": slot[1]})
            ):
                raise FingerprintError("Invalid or duplicate saved reference slot.")
            answer = extract_answer(row.get("raw_content"), probes[slot[0]])
            if list(answer.indices) != row.get("ranking"):
                raise FingerprintError("Saved reference answer/ranking mismatch.")
            seen.add(slot)
        expected = {(pid, rep) for pid in probes for rep in range(repeats)}
        write_json(target, corpus, overwrite=True)
        # Journal records every attempt before success enrollment, including HTTP and format failures.
        with (root / f"{name}.attempts.jsonl").open("a", encoding="utf-8") as journal:

            def run(pid, rep):
                if fatal.is_set():
                    return
                last_error = ""
                for attempt in range(1, retries + 2):
                    pacer.wait()
                    if fatal.is_set():
                        return
                    row = {
                        "model": name,
                        "probe_id": pid,
                        "repeat": rep,
                        "attempt": attempt,
                        "suite_sha256": suite["sha256"],
                        "request": config,
                        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
                    }
                    retryable = True
                    delay = 0
                    try:
                        result = client.generate(probes[pid]["prompt"])
                        row.update(result)
                        row["raw_content"] = row.pop("content")
                        answer = extract_answer(row["raw_content"], probes[pid])
                        row.update(ranking=list(answer.indices), extraction=answer.method)
                    except RequestError as exc:
                        row["error"] = {"message": str(exc), "status": exc.status, "retryable": exc.retryable}
                        retryable = exc.retryable
                        delay = exc.retry_after
                        if exc.status in {400, 401, 402, 403, 404}:
                            fatal.set()
                    except FingerprintError as exc:
                        row["error"] = {"message": str(exc), "type": "invalid_answer", "retryable": True}
                    with mutex:
                        journal.write(json.dumps(client.redact(row), ensure_ascii=False) + "\n")
                        journal.flush()
                        if "error" not in row:
                            row["sample_id"] = digest({**identity, "probe_id": pid, "repeat": rep})
                            row["seconds"] = row.get("seconds", 0.0)
                            corpus["samples"].append(row)
                            seen.add((pid, rep))
                            corpus["samples"].sort(key=lambda r: (r["probe_id"], r["repeat"]))
                            write_json(target, client.redact(corpus), overwrite=True)
                            if progress:
                                progress(
                                    {"model": name, "valid": len(seen), "target": len(expected), "probe": pid}
                                )
                            return
                    last_error = row["error"]["message"]
                    if not retryable or attempt > retries or fatal.is_set():
                        break
                    time.sleep(
                        max(delay, min(30.0, retry_base * 2 ** (attempt - 1)) * random.uniform(0.8, 1.2))
                    )
                with mutex:
                    failures.append({"probe_id": pid, "repeat": rep, "error": last_error})

            with ThreadPoolExecutor(max_workers=workers) as pool:
                jobs = sorted(expected - seen)
                random.Random(digest(identity)).shuffle(jobs)
                for future in as_completed([pool.submit(run, pid, rep) for pid, rep in jobs]):
                    future.result()
    return {
        "path": str(target),
        "model": name,
        "valid": len(seen),
        "target": len(expected),
        "complete": seen == expected,
        "failures": failures,
        "missing": [{"probe_id": p, "repeat": r} for p, r in sorted(expected - seen)],
    }


def load_references(paths, suite):
    probes = {p["id"]: p for p in suite["probes"]}
    rows = []
    ids = set()
    models = set()
    for path in paths:
        corpus = read_json(path)
        if corpus.get("suite_sha256") != suite["sha256"]:
            raise FingerprintError(f"Reference belongs to a different suite: {path}")
        name = safe_model_name(corpus.get("model"))
        if name in models:
            raise FingerprintError("Supply one reference JSON per model; duplicate model: " + name)
        models.add(name)
        if (
            not isinstance(corpus.get("samples"), list)
            or not corpus.get("samples")
            or not isinstance(corpus.get("request"), dict)
            or not isinstance(corpus.get("dataset"), str)
            or not corpus["dataset"]
        ):
            raise FingerprintError("Invalid reference samples, request or dataset.")
        for row in corpus.get("samples", []):
            if not isinstance(row, dict):
                raise FingerprintError("Reference sample must be an object.")
            pid = row.get("probe_id")
            if (
                pid not in probes
                or row.get("model") != name
                or row.get("request") != corpus.get("request")
                or row.get("suite_sha256") != suite["sha256"]
                or row.get("error")
                or type(row.get("repeat")) is not int
                or row["repeat"] < 0
            ):
                raise FingerprintError("Reference header/sample mismatch.")
            answer = extract_answer(row.get("raw_content"), probes[pid])
            if list(answer.indices) != row.get("ranking"):
                raise FingerprintError("Reference raw answer differs from saved ranking.")
            sid = row.get("sample_id")
            slot = (name, pid, row.get("repeat"))
            if not isinstance(sid, str) or not sid or sid in ids or slot in ids:
                raise FingerprintError("Duplicate/missing sample ID or reference slot.")
            identity = {k: corpus[k] for k in ["suite_sha256", "model", "request", "dataset"]}
            if sid != digest({**identity, "probe_id": pid, "repeat": row["repeat"]}):
                raise FingerprintError("Reference sample ID differs from its identity.")
            ids.update([sid, slot])
            rows.append(row)
    if not rows:
        raise FingerprintError("No valid references supplied.")
    return rows
