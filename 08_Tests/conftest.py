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


class MockLLM:
    """Stands in for OllamaService. Returns a canned response or raises."""

    def __init__(self, response=None, error=None, model="mock-model"):
        self.response = response
        self.error = error
        self.model = model
        self.calls = []

    def chat_json(self, system, user, schema):
        self.calls.append({"system": system, "user": user, "schema": schema})
        if self.error is not None:
            raise self.error
        return self.response
