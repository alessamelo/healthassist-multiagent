"""Typed LangGraph state for the HealthAssist workflow (Phase 2)."""

from __future__ import annotations

import importlib
from typing import Any, Dict, Optional, TypedDict

_schemas = importlib.import_module("04_Schemas")
ValidationReport = _schemas.ValidationReport
PatientSummary = _schemas.PatientSummary
WorkflowError = _schemas.WorkflowError
WorkflowResponse = _schemas.WorkflowResponse
WorkflowStatus = _schemas.WorkflowStatus

# Key under which the frontend places its payload in the initial state
# (01_Frontend/config.py -> STATE_INPUT_KEY).
INPUT_KEY = "patient_data"


class HealthAssistState(TypedDict, total=False):
    # Input: raw payload from the frontend (patient + laboratory forms).
    patient_data: Dict[str, Any]
    # Output of the Input Validator Agent.
    validation: Optional[ValidationReport]
    # Output of the Patient Data Agent (only when validation passed).
    patient_summary: Optional[PatientSummary]
    # Overall outcome after routing.
    workflow_status: WorkflowStatus
    # Set only when a node fails unexpectedly.
    error: Optional[WorkflowError]
    # Final structured response consumed by the frontend.
    response: WorkflowResponse
