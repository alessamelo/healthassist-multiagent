"""
HealthAssist LangGraph workflow - Phase 2.

    START -> input_validator --valid--> patient_data_agent -> END
                             --invalid / incomplete / error--> END

Validation failures stop the workflow and return the validation errors.
No laboratory analysis, retrieval, safety screening or clinical integration
is performed in this phase.

Entry points:
    graph                                         compiled workflow (frontend)
    build_workflow(agent=None, patient_agent=None) factory (tests can inject agents)
    run_workflow(patient_data)                    returns a WorkflowResponse
"""

from __future__ import annotations

import importlib
from typing import Any, Optional

from langgraph.graph import END, START, StateGraph

from .routing import (NODE_INPUT_VALIDATOR, NODE_PATIENT_DATA, ROUTE_MAP,
                      build_response, route_after_validation, workflow_status)
from .state import INPUT_KEY, HealthAssistState

InputValidatorAgent = importlib.import_module("02_Agents.input_validator_agent").InputValidatorAgent
PatientDataAgent = importlib.import_module("02_Agents.patient_data_agent").PatientDataAgent

_schemas = importlib.import_module("04_Schemas")
WorkflowError = _schemas.WorkflowError
WorkflowResponse = _schemas.WorkflowResponse
WorkflowStatus = _schemas.WorkflowStatus


def _error(node: str, exc: Exception, what: str) -> "WorkflowError":
    return WorkflowError(node=node, error_type=type(exc).__name__,
                         message=f"The {what} failed unexpectedly: {exc}")


def _finalize(state: HealthAssistState, update: dict) -> dict:
    """Attach the overall status and response for the merged state."""
    merged = {**state, **update}
    update["workflow_status"] = workflow_status(merged)
    update["response"] = build_response(merged)
    return update


def make_input_validator_node(agent: Optional[Any] = None):
    """input_validator node. Exceptions become an explicit error state."""
    agent = agent or InputValidatorAgent()

    def input_validator_node(state: HealthAssistState) -> dict:
        try:
            update = {"validation": agent.run(state.get(INPUT_KEY)), "error": None}
        except Exception as exc:  # noqa: BLE001 - reported as structured error
            update = {"validation": None,
                      "error": _error(NODE_INPUT_VALIDATOR, exc, "input validator")}
        return _finalize(state, update)

    return input_validator_node


def make_patient_data_node(agent: Optional[Any] = None):
    """patient_data_agent node. Runs only on validated data."""
    agent = agent or PatientDataAgent()

    def patient_data_node(state: HealthAssistState) -> dict:
        validation = state.get("validation")
        try:
            if validation is None or validation.validated_data is None:
                raise ValueError("no validated data is available")
            update = {"patient_summary": agent.run(validation.validated_data), "error": None}
        except Exception as exc:  # noqa: BLE001 - reported as structured error
            update = {"patient_summary": None,
                      "error": _error(NODE_PATIENT_DATA, exc, "patient data agent")}
        return _finalize(state, update)

    return patient_data_node


def build_workflow(agent: Optional[Any] = None, patient_agent: Optional[Any] = None):
    builder = StateGraph(HealthAssistState)
    builder.add_node(NODE_INPUT_VALIDATOR, make_input_validator_node(agent))
    builder.add_node(NODE_PATIENT_DATA, make_patient_data_node(patient_agent))
    builder.add_edge(START, NODE_INPUT_VALIDATOR)
    builder.add_conditional_edges(NODE_INPUT_VALIDATOR, route_after_validation, ROUTE_MAP)
    builder.add_edge(NODE_PATIENT_DATA, END)
    return builder.compile()


graph = build_workflow()


def run_workflow(patient_data: Any) -> "WorkflowResponse":
    """Run the workflow once and return the structured response."""
    final_state = graph.invoke({INPUT_KEY: patient_data})
    return final_state["response"]
