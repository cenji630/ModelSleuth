"""Run one complete suite, checkpoint every valid answer and score only complete results."""

import uuid
from pathlib import Path

from .calibration import apply_head
from .collection import collect
from .config import public_config, safe_model_name
from .storage import FingerprintError, job_lock, read_json, write_json


def detect(client, bank, output_dir, *, name="target", resume=False, head=None, **options):
    safe_model_name(name)
    with job_lock(Path(output_dir) / ".detect.lock"):
        return _detect(client, bank, output_dir, name=name, resume=resume, head=head, **options)


def _detect(client, bank, output_dir, *, name, resume, head, **options):
    root = Path(output_dir)
    run_path = root / "run.json"
    identity = {"bank_sha256": bank.sha256, "name": name, "request": public_config(client.config)}
    if run_path.exists():
        if not resume:
            raise FingerprintError(
                "Detection directory already has a run; use --resume or choose a new path."
            )
        run = read_json(run_path)
        if (
            not isinstance(run.get("run_id"), str)
            or not run["run_id"]
            or any(run.get(k) != v for k, v in identity.items())
        ):
            raise FingerprintError(
                "Cannot resume detection with a different bank, name or API configuration."
            )
    else:
        run = {"run_id": uuid.uuid4().hex, **identity}
        write_json(run_path, run)
    outcome = collect(
        client,
        bank.suite,
        name,
        root / "responses",
        repeats=1,
        resume=resume,
        dataset=run["run_id"],
        **options,
    )
    run["collection"] = outcome
    corpus = read_json(outcome["path"])
    run["request"] = corpus["request"]
    run["answers"] = {r["probe_id"]: r["raw_content"] for r in corpus["samples"]}
    if outcome["complete"]:
        result = bank.predict(run["answers"])
        run["result"] = apply_head(bank, result, head) if head is not None else result
    else:
        run["result"] = {"error": "incomplete_requests", "missing": outcome["missing"]}
    write_json(run_path, run, overwrite=True)
    return run
