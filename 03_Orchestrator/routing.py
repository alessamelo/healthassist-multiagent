"""
Routing logic for the Phase 1 workflow.

START -> input_validator -> route_after_validation -> END

All three routes currently end the workflow. The "valid" route is the point
where the next agent will be connected in a later phase.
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

ROUTE_VALID = "valid"
ROUTE_INVALID = "invalid"      # invalid or incomplete input
ROUTE_ERROR = "error"          # unexpected execution error

ROUTE_MAP: Dict[str, str] = {
    ROUTE_VALID: END,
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
    """Conditional-edge function used by the LangGraph workflow."""
    return decide_route(state)


def build_response(state: HealthAssistState) -> "WorkflowResponse":
    """Structured final response for the chosen route."""
    route = decide_route(state)
    validation = state.get("validation")

    if route == ROUTE_VALID:
        return WorkflowResponse(
            status=WorkflowStatus.VALIDATION_PASSED,
            message="Input validation completed successfully.",
            validation=validation,
        )
    if route == ROUTE_INVALID:
        return WorkflowResponse(
            status=WorkflowStatus.VALIDATION_FAILED,
            message=validation.message,
            validation=validation,
        )
    error = state.get("error")
    return WorkflowResponse(
        status=WorkflowStatus.ERROR,
        message=error.message if error else "The validator did not return a result.",
        validation=validation,
        error=error,
    )
