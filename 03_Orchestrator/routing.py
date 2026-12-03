"""
Routing logic of the HealthAssist workflow: node names, the three conditional
edges, and the final response.

    route_after_validation   valid -> continue | invalid / error -> END
    route_after_triage       EMERGENCY | RENAL | HEPATIC | NEEDS_INFO   (R5)
    route_after_check        retry -> report_writer | done -> END       (R7 loop)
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
MAX_ATTEMPTS = importlib.import_module("02_Agents.evidence_checker").MAX_ATTEMPTS

# ---------------------------------------------------------------------------
# Node names
# ---------------------------------------------------------------------------
NODE_INPUT_VALIDATOR = "input_validator"
NODE_PATIENT_DATA = "patient_data_agent"
NODE_LABORATORY = "laboratory_agent"
NODE_TRIAGE = "triage_router"
NODE_EMERGENCY = "emergency_report"
NODE_RENAL_RETRIEVAL = "renal_retrieval"
NODE_HEPATIC_RETRIEVAL = "hepatic_retrieval"
NODE_NEEDS_INFO = "needs_info_report"
NODE_REPORT_WRITER = "report_writer"
NODE_EVIDENCE_CHECKER = "evidence_checker"


# ---------------------------------------------------------------------------
# 1. After validation
# ---------------------------------------------------------------------------
ROUTE_VALID = "valid"
ROUTE_INVALID = "invalid"      # invalid or incomplete input
ROUTE_ERROR = "error"          # unexpected execution error

ROUTE_MAP: Dict[str, str] = {
    ROUTE_VALID: NODE_PATIENT_DATA,
    ROUTE_INVALID: END,
    ROUTE_ERROR: END,
}


def route_after_validation(state: HealthAssistState) -> str:
    if state.get("error") is not None or state.get("validation") is None:
        return ROUTE_ERROR
    if state["validation"].status == ValidationStatus.VALID:
        return ROUTE_VALID
    return ROUTE_INVALID


# ---------------------------------------------------------------------------
# 2. After triage (the four named routes)
# ---------------------------------------------------------------------------
TRIAGE_ROUTES: Dict[str, str] = {
    "EMERGENCY": NODE_EMERGENCY,
    "RENAL": NODE_RENAL_RETRIEVAL,
    "HEPATIC": NODE_HEPATIC_RETRIEVAL,
    "NEEDS_INFO": NODE_NEEDS_INFO,
    ROUTE_ERROR: END,
}


def route_after_triage(state: HealthAssistState) -> str:
    if state.get("error") is not None or state.get("triage") is None:
        return ROUTE_ERROR
    return state["triage"].route.value


# ---------------------------------------------------------------------------
# 3. After the evidence check (retry loop)
# ---------------------------------------------------------------------------
CHECK_ROUTES: Dict[str, str] = {"retry": NODE_REPORT_WRITER, "done": END}


def should_retry(state: HealthAssistState, max_attempts: int = MAX_ATTEMPTS) -> bool:
    """Retry only if the check failed, there is evidence to use, and we
    have not reached the maximum number of attempts.

    `max_attempts` defaults to the production value (MAX_ATTEMPTS = 2);
    max_attempts=1 disables the retry loop (experiment E3, condition B)."""
    check = state.get("evidence_check")
    return (state.get("error") is None and check is not None and not check.passed
            and bool(state.get("retrieved_evidence"))
            and state.get("report_attempts", 0) < max_attempts)


def route_after_check(state: HealthAssistState, max_attempts: int = MAX_ATTEMPTS) -> str:
    return "retry" if should_retry(state, max_attempts) else "done"


# ---------------------------------------------------------------------------
# Final response
# ---------------------------------------------------------------------------
def workflow_status(state: HealthAssistState) -> "WorkflowStatus":
    if state.get("error") is not None or state.get("validation") is None:
        return WorkflowStatus.ERROR
    if state["validation"].status != ValidationStatus.VALID:
        return WorkflowStatus.VALIDATION_FAILED
    if state.get("final_report") is not None:
        return WorkflowStatus.REPORT_COMPLETED
    if state.get("patient_summary") is not None:
        return WorkflowStatus.PATIENT_DATA_COMPLETED
    return WorkflowStatus.VALIDATION_PASSED


_MESSAGES = {
    WorkflowStatus.VALIDATION_PASSED: "Input validation completed successfully.",
    WorkflowStatus.PATIENT_DATA_COMPLETED:
        "Input validated and patient information organized successfully.",
    WorkflowStatus.REPORT_COMPLETED: "The laboratory report was generated successfully.",
}


def build_response(state: HealthAssistState) -> "WorkflowResponse":
    """Collect everything produced so far into one structured response."""
    status = workflow_status(state)
    validation, error = state.get("validation"), state.get("error")
    if status == WorkflowStatus.ERROR:
        message = error.message if error else "The validator did not return a result."
    elif status == WorkflowStatus.VALIDATION_FAILED:
        message = validation.message
    else:
        message = _MESSAGES[status]

    return WorkflowResponse(
        status=status, message=message, validation=validation, error=error,
        patient_summary=state.get("patient_summary"),
        laboratory_analysis=state.get("laboratory_analysis"),
        safety_screening=state.get("safety_screening"),
        triage=state.get("triage"),
        retrieved_evidence=state.get("retrieved_evidence") or [],
        final_report=state.get("final_report"),
    )
