"""Deterministic digests, JSON artifacts and exclusive job ownership."""

import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path


class FingerprintError(ValueError):
    """A configuration, data or workflow problem safe to display to the caller."""


def digest(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def read_json(path):
    try:

        def reject_constant(value):
            raise ValueError("Non-finite JSON constant: " + value)

        value = json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=reject_constant)
    except (OSError, UnicodeError, ValueError) as exc:
        raise FingerprintError(f"Cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise FingerprintError(f"Expected a top-level JSON object: {path}")
    return value


def write_json(path, value, *, overwrite=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if not overwrite:
        try:
            with path.open("x", encoding="utf-8") as f:
                f.write(text)
        except FileExistsError as exc:
            raise FingerprintError(f"Output exists: {path}; choose a new path.") from exc
    else:
        temporary = path.with_name(path.name + ".tmp")
        with temporary.open("w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        temporary.replace(path)


def seal(body):
    return {**body, "sha256": digest(body)}


def unseal(value, *, required=()):
    if not isinstance(value, dict):
        raise FingerprintError("Expected a JSON object.")
    missing = set(required) - value.keys()
    if missing:
        raise FingerprintError("Missing fields: " + ", ".join(sorted(missing)))
    body = {k: v for k, v in value.items() if k != "sha256"}
    if value.get("sha256") != digest(body):
        raise FingerprintError("Artifact digest differs; the file was modified or is incomplete.")
    return body


@contextmanager
def job_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise FingerprintError(
            f"Job lock exists: {path}. If a process crashed, verify it has stopped before deleting the lock."
        ) from exc
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        path.unlink(missing_ok=True)
