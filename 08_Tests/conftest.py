"""Shared pytest setup: make the numbered packages importable and provide
synthetic (non-patient) test data."""

import copy
import importlib
import os
import sys
from pathlib import Path

import pytest

# Tests never call a real Ollama server. LLM behaviour is tested with mocks.
os.environ["HEALTHASSIST_USE_LLM"] = "0"

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load(module: str):
    return importlib.import_module(module)


# Synthetic payload with exactly the structure produced by the frontend
# (01_Frontend/components/patient_form.py::build_patient_payload).
VALID_PAYLOAD = {
    "demographics": {"age": 45, "sex": "Female"},
    "symptoms": {
        "description": "Synthetic test symptom description.",
        "duration": "3 days",
        "additional_context": None,
    },
    "medical_history": ["synthetic condition A"],
    "medications": ["synthetic medication B"],
    "laboratory_results": [
        {"test": "Test analyte 1", "value": 1.1, "unit": "mg/dL",
         "date": "2026-01-15", "reference_interval": {"lower": 0.5, "upper": 1.3}},
        {"test": "Test analyte 2", "value": 30, "unit": "U/L",
         "date": None, "reference_interval": {"lower": None, "upper": 40}},
    ],
}


@pytest.fixture
def payload():
    return copy.deepcopy(VALID_PAYLOAD)


import json as _json
from typing import Any, List

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class MockChatModel(BaseChatModel):
    """LangChain chat model that stands in for ChatOllama in unit tests.

    response: dict (sent as JSON) or str returned on every call.
    error:    exception raised instead of answering.
    calls:    one entry per call, {"system": ..., "user": <last human message>}.
    """

    response: Any = None
    error: Any = None
    model: str = "mock-model"
    calls: List[dict] = Field(default_factory=list)

    def __init__(self, response=None, error=None, **kwargs):
        super().__init__(response=response, error=error, **kwargs)

    @property
    def _llm_type(self) -> str:
        return "mock-chat-model"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls.append({
            "system": messages[0].content if messages else "",
            "user": messages[-1].content if messages else "",
            "n_messages": len(messages),
        })
        if self.error is not None:
            raise self.error
        content = self.response if isinstance(self.response, str) else _json.dumps(self.response)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])


# Backwards-compatible name used in older tests.
MockLLM = MockChatModel
