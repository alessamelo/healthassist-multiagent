"""
HealthAssist LangGraph workflow - Phase 1.

    START -> input_validator -> (conditional routing) -> END

Only the Input Validator Agent is executed. No clinical processing happens in
this phase.

Entry points:
    graph                      compiled workflow (used by the Streamlit frontend)
    build_workflow(agent=None) factory, accepts a custom agent for testing
    run_workflow(patient_data) convenience function returning a WorkflowResponse
"""

from __future__ import annotations

import importlib
from typing import Any, Optional

from langgraph.graph import START, StateGraph

from .routing import ROUTE_MAP, build_response, decide_route, route_after_validation
from .state import INPUT_KEY, HealthAssistState

_agents = importlib.import_module("02_Agents.input_validator_agent")
InputValidatorAgent = _agents.InputValidatorAgent

_schemas = importlib.import_module("04_Schemas")
WorkflowError = _schemas.WorkflowError
WorkflowResponse = _schemas.WorkflowResponse
WorkflowStatus = _schemas.WorkflowStatus

NODE_INPUT_VALIDATOR = "input_validator"

_STATUS_BY_ROUTE = {
    "valid": WorkflowStatus.VALIDATION_PASSED,
    "invalid": WorkflowStatus.VALIDATION_FAILED,
    "error": WorkflowStatus.ERROR,
}


def make_input_validator_node(agent: Optional[Any] = None):
    """Create the input_validator node. Unexpected exceptions are converted
    into an explicit error state instead of crashing the graph."""
    agent = agent or InputValidatorAgent()

    def input_validator_node(state: HealthAssistState) -> dict:
        update: dict = {}
        try:
            update["validation"] = agent.run(state.get(INPUT_KEY))
            update["error"] = None
        except Exception as exc:  # noqa: BLE001 - reported as structured error
            update["validation"] = None
            update["error"] = WorkflowError(
                node=NODE_INPUT_VALIDATOR,
                error_type=type(exc).__name__,
                message=f"The input validator failed unexpectedly: {exc}",
            )
        route = decide_route(update)
        update["workflow_status"] = _STATUS_BY_ROUTE[route]
        update["response"] = build_response(update)
        return update

    return input_validator_node


def build_workflow(agent: Optional[Any] = None):
    builder = StateGraph(HealthAssistState)
    builder.add_node(NODE_INPUT_VALIDATOR, make_input_validator_node(agent))
    builder.add_edge(START, NODE_INPUT_VALIDATOR)
    builder.add_conditional_edges(NODE_INPUT_VALIDATOR, route_after_validation, ROUTE_MAP)
    return builder.compile()


graph = build_workflow()


def run_workflow(patient_data: Any) -> "WorkflowResponse":
    """Run the workflow once and return the structured response."""
    final_state = graph.invoke({INPUT_KEY: patient_data})
    return final_state["response"]
