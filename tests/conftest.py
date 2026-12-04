import pytest

from model_fingerprint.config import validate_suite
from model_fingerprint.demo import synthetic_corpus


@pytest.fixture
def suite():
    return validate_suite(
        {
            "probes": [
                {
                    "id": "toy",
                    "count": 3,
                    "options": [f"choice-{i}" for i in range(8)],
                    "prompt": "Select three distinct IDs from01..08. Return IDs only.",
                },
                {
                    "id": "toy-two",
                    "count": 3,
                    "options": [f"item-{i}" for i in range(8)],
                    "prompt": "Select three distinct IDs from01..08, in order.",
                },
            ],
        }
    )


@pytest.fixture
def rows(suite):
    return [r for name in ["demo-alpha", "demo-beta"] for r in synthetic_corpus(suite, name)["samples"]]


@pytest.fixture
def config():
    return {
        "protocol": "openai-chat",
        "endpoint": "https://example.test/v1/chat/completions",
        "model": "wire/model",
        "params": {"reasoning_effort": "medium"},
        "stream": False,
    }
