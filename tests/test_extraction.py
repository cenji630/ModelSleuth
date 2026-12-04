import pytest

from model_fingerprint.extraction import extract_answer
from model_fingerprint.storage import FingerprintError


@pytest.mark.parametrize(
    "text",
    [
        "01 02 03",
        "1,2,3",
        "[1, 2, 3]",
        '{"answer":[1,2,3]}',
        "Explanation.\n01 02 03",
        "```json\n[1,2,3]\n```",
        "Explanation\n<answer>01 02 03</answer>",
    ],
)
def test_extracts_only_complete_answer(text, suite):
    assert extract_answer(text, suite["probes"][0]).indices == (1, 2, 3)


@pytest.mark.parametrize(
    "text",
    [
        "01 02 03 Jimmy: empty",
        "01 02 03 04",
        "01 02 02",
        "00 02 03",
        "09 02 03",
        "01 02",
        "",
        "I refuse",
        "1.0 2.0 3.0",
        "[true,2,3]",
        "01 02 03\nI have more to say",
        "01 02 0301 02 03",
    ],
)
def test_rejects_prefixes_duplicates_refusals_and_malformed_numbers(text, suite):
    with pytest.raises(FingerprintError):
        extract_answer(text, suite["probes"][0])
