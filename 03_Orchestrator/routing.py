"""
Routing logic for the HealthAssist workflow (Phase 2).

START -> input_validator --(valid)--------------> patient_data_agent -> END
                         --(invalid/incomplete)--> END
                         --(error)---------------> END
"""

from __future__ import annotations

import importlib
from typing import Dict

from langgraph.graph import END

from .state import HealthAssistState

_schemas = importlib.import_module("04_Schemas")
ValidationStatus = _schemas.ValidationStatus
WorkflowResponse = _schemas.WorkflowResponse
WorkflowStatus = _schemas.WorkflowStatus

# Node names
NODE_INPUT_VALIDATOR = "input_validator"
NODE_PATIENT_DATA = "patient_data_agent"

# Routes after validation
ROUTE_VALID = "valid"
ROUTE_INVALID = "invalid"      # invalid or incomplete input
ROUTE_ERROR = "error"          # unexpected execution error

ROUTE_MAP: Dict[str, str] = {
    ROUTE_VALID: NODE_PATIENT_DATA,
    ROUTE_INVALID: END,
    ROUTE_ERROR: END,
}


def decide_route(state: HealthAssistState) -> str:
    """Pure decision function based on the validator output."""
    if state.get("error") is not None:
        return ROUTE_ERROR
    validation = state.get("validation")
    if validation is None:
        return ROUTE_ERROR
    if validation.status == ValidationStatus.VALID:
        return ROUTE_VALID
    return ROUTE_INVALID


def route_after_validation(state: HealthAssistState) -> str:
    """Conditional-edge function used after the input_validator node."""
    return decide_route(state)


def workflow_status(state: HealthAssistState) -> "WorkflowStatus":
    """Overall status for the current state."""
    route = decide_route(state)
    if route == ROUTE_ERROR:
        return WorkflowStatus.ERROR
    if route == ROUTE_INVALID:
        return WorkflowStatus.VALIDATION_FAILED
    if state.get("patient_summary") is not None:
        return WorkflowStatus.PATIENT_DATA_COMPLETED
    return WorkflowStatus.VALIDATION_PASSED


_MESSAGES = {
    WorkflowStatus.VALIDATION_PASSED: "Input validation completed successfully.",
    WorkflowStatus.PATIENT_DATA_COMPLETED:
        "Input validated and patient information organized successfully.",
}


def build_response(state: HealthAssistState) -> "WorkflowResponse":
    """Structured response reflecting everything produced so far."""
    status = workflow_status(state)
    validation = state.get("validation")
    error = state.get("error")

    if status == WorkflowStatus.ERROR:
        message = error.message if error else "The validator did not return a result."
    elif status == WorkflowStatus.VALIDATION_FAILED:
        message = validation.message
    else:
        message = _MESSAGES[status]

    return WorkflowResponse(
        status=status,
        message=message,
        validation=validation,
        patient_summary=state.get("patient_summary"),
        error=error,
    )
