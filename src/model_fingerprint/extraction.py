"""Conservative answer extraction: complete rankings only, never a valid prefix of junk."""

import json
import re
from dataclasses import dataclass

from .storage import FingerprintError


@dataclass(frozen=True)
class Answer:
    indices: tuple[int, ...]  # Public artifacts use one-based IDs.
    method: str

    @property
    def text(self):
        return " ".join(f"{i:02d}" for i in self.indices)


def _valid(values, probe):
    return (
        isinstance(values, (list, tuple))
        and len(values) == probe["count"]
        and all(type(v) is int and 1 <= v <= len(probe["options"]) for v in values)
        and len(set(values)) == len(values)
    )


def _parse(text, probe):
    try:
        value = json.loads(text)
        if isinstance(value, dict) and set(value) == {"answer"}:
            value = value["answer"]
        if _valid(value, probe):
            return tuple(value), "json"
    except (json.JSONDecodeError, TypeError):
        pass
    if re.fullmatch(r"\d+(?:[\s,，]+\d+)*", text):
        values = [int(n) for n in re.findall(r"\d+", text)]
        if _valid(values, probe):
            return tuple(values), "numbers"
    return None


def extract_answer(text, probe):
    if not isinstance(text, str) or not text.strip():
        raise FingerprintError("Empty answer.")
    text = text.strip()
    candidates = [(text, "full")]
    fenced = re.fullmatch(r"```(?:json|text)?\s*\n(.*?)\n```", text, re.S)
    if fenced:
        candidates.append((fenced.group(1).strip(), "code-block"))
    last = text.splitlines()[-1].strip()
    if last != text:
        candidates.append((last, "final-line"))
    tagged = re.search(r"<answer>\s*(.*?)\s*</answer>\s*$", text, re.S)
    if tagged:
        candidates.append((tagged.group(1), "answer-tag"))
    for candidate, method in candidates:
        parsed = _parse(candidate, probe)
        if parsed:
            values, parser = parsed
            return Answer(values, f"{method}:{parser}")
    raise FingerprintError(
        f"Expected exactly {probe['count']} distinct option IDs in1..{len(probe['options'])}."
    )
