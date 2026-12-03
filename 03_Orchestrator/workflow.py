"""
HealthAssist LangGraph workflow (R7: StateGraph with typed state, conditional
edges and a retry loop).

START -> input_validator --invalid--> END
             | valid
             v
         patient_data_agent -> laboratory_agent -> triage_router
                                                       |
      +----------------+-----------------+-------------+------------------+
      | EMERGENCY      | RENAL           | HEPATIC                        | NEEDS_INFO
      v                v                 v                                v
 emergency_report  renal_retrieval   hepatic_retrieval              needs_info_report
      |                +--------+--------+                                |
      v                         v                                         v
     END                  report_writer <-----+                          END
                                |             | retry (once)
                                v             |
                          evidence_checker ---+
                                | done
                                v
                               END

Entry points:
    graph                      compiled workflow (used by the frontend)
    build_workflow(...)        factory; tests inject fake agents
    run_workflow(patient_data) returns a WorkflowResponse
"""

from __future__ import annotations

import importlib
from typing import Any, Callable, Optional

from langgraph.graph import END, START, StateGraph

from . import routing as r
from .state import INPUT_KEY, HealthAssistState

_schemas = importlib.import_module("04_Schemas")
WorkflowError = _schemas.WorkflowError
ValidationStatus = _schemas.ValidationStatus
WorkflowResponse = _schemas.WorkflowResponse


def _agent(module: str, cls: str):
    return getattr(importlib.import_module(f"02_Agents.{module}"), cls)


_reports = importlib.import_module("02_Agents.report_writer_agent")
_checker = importlib.import_module("02_Agents.evidence_checker")


# ---------------------------------------------------------------------------
# Error handling shared by all nodes
# ---------------------------------------------------------------------------
def safe_node(name: str, fn: Callable[[HealthAssistState], dict]):
    """Wrap a node so that:
      - it does nothing if an earlier node already failed,
      - an unexpected exception becomes a structured error (not a crash)."""
    def node(state: HealthAssistState) -> dict:
        if state.get("error") is not None:
            return {}
        try:
            return fn(state)
        except Exception as exc:  # noqa: BLE001 - reported to the user
            error = WorkflowError(node=name, error_type=type(exc).__name__,
                                  message=f"The {name} step failed unexpectedly: {exc}")
            return {"error": error, "response": r.build_response({**state, "error": error})}
    return node


def _data(state: HealthAssistState) -> dict:
    """The validated patient payload."""
    return state["validation"].validated_data


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------
def build_workflow(validator: Optional[Any] = None, patient_agent: Optional[Any] = None,
                   lab_agent: Optional[Any] = None, router: Optional[Any] = None,
                   retriever: Optional[Any] = None, writer: Optional[Any] = None,
                   max_report_attempts: Optional[int] = None):
    """Build and compile the graph. Every agent can be replaced (tests, experiments).

    max_report_attempts: report-writer attempts allowed by the evidence-checker
    loop. None keeps the production value (evidence_checker.MAX_ATTEMPTS = 2);
    1 disables the reflection/retry loop (experiment E3, condition B).
    """
    max_attempts = r.MAX_ATTEMPTS if max_report_attempts is None else int(max_report_attempts)
    if max_attempts < 1:
        raise ValueError("max_report_attempts must be at least 1")
    validator = validator or _agent("input_validator_agent", "InputValidatorAgent")()
    patient_agent = patient_agent or _agent("patient_data_agent", "PatientDataAgent")()
    lab_agent = lab_agent or _agent("laboratory_agent", "LaboratoryAgent")()
    router = router or _agent("triage_router_agent", "TriageRouterAgent")()
    retriever = retriever or _agent("medical_retrieval_agent", "MedicalRetrievalAgent")()
    writer = writer or _agent("report_writer_agent", "ReportWriterAgent")()

    # -- node functions (each returns only the keys it changes) -------------
    def input_validator(state):
        validation = validator.run(state.get(INPUT_KEY))
        update = {"validation": validation}
        if validation.status != ValidationStatus.VALID:
            # The workflow stops here: return the response for the validation screen.
            update["response"] = r.build_response({**state, **update})
        return update

    def patient_data(state):
        return {"patient_summary": patient_agent.run(_data(state))}

    def laboratory(state):
        analysis, safety = lab_agent.run(_data(state))
        return {"laboratory_analysis": analysis, "safety_screening": safety}

    def triage(state):
        return {"triage": router.run(state["laboratory_analysis"], state["safety_screening"])}

    def retrieval(system: str):
        def node(state):
            symptoms = (_data(state).get("symptoms") or {}).get("description") or ""
            return {"retrieved_evidence": retriever.run(state["laboratory_analysis"],
                                                        system, symptoms)}
        return node

    def report_writer(state):
        previous = state.get("evidence_check")
        feedback = previous.problems if previous and not previous.passed else []
        report = writer.run(state["triage"].route, state["laboratory_analysis"],
                            state["safety_screening"], state.get("retrieved_evidence", []),
                            _data(state), feedback)
        return {"final_report": report, "report_attempts": state.get("report_attempts", 0) + 1}

    def evidence_checker(state):
        evidence = state.get("retrieved_evidence", [])
        check = _checker.check_report(state["final_report"], evidence,
                                      state["report_attempts"])
        update = {"evidence_check": check}
        if not check.passed and not r.should_retry({**state, **update}, max_attempts):
            # No more retries: keep only the explanations backed by a source.
            update["final_report"] = _checker.remove_unsupported(state["final_report"], evidence)
        return update

    def emergency(state):
        return {"final_report": _reports.emergency_report(state["safety_screening"])}

    def needs_info(state):
        return {"final_report": _reports.needs_info_report(state["laboratory_analysis"],
                                                           state["safety_screening"])}

    # -- nodes ----------------------------------------------------------------
    builder = StateGraph(HealthAssistState)
    builder.add_node(r.NODE_INPUT_VALIDATOR, safe_node(r.NODE_INPUT_VALIDATOR, input_validator))
    for name, fn in [(r.NODE_PATIENT_DATA, patient_data),
                     (r.NODE_LABORATORY, laboratory),
                     (r.NODE_TRIAGE, triage),
                     (r.NODE_EMERGENCY, emergency),
                     (r.NODE_RENAL_RETRIEVAL, retrieval("renal")),
                     (r.NODE_HEPATIC_RETRIEVAL, retrieval("hepatic")),
                     (r.NODE_NEEDS_INFO, needs_info),
                     (r.NODE_REPORT_WRITER, report_writer),
                     (r.NODE_EVIDENCE_CHECKER, evidence_checker)]:
        builder.add_node(name, safe_node(name, fn))

    # -- edges ----------------------------------------------------------------
    builder.add_edge(START, r.NODE_INPUT_VALIDATOR)
    builder.add_conditional_edges(r.NODE_INPUT_VALIDATOR, r.route_after_validation, r.ROUTE_MAP)
    builder.add_edge(r.NODE_PATIENT_DATA, r.NODE_LABORATORY)
    builder.add_edge(r.NODE_LABORATORY, r.NODE_TRIAGE)
    builder.add_conditional_edges(r.NODE_TRIAGE, r.route_after_triage, r.TRIAGE_ROUTES)
    builder.add_edge(r.NODE_RENAL_RETRIEVAL, r.NODE_REPORT_WRITER)
    builder.add_edge(r.NODE_HEPATIC_RETRIEVAL, r.NODE_REPORT_WRITER)
    builder.add_edge(r.NODE_REPORT_WRITER, r.NODE_EVIDENCE_CHECKER)
    builder.add_conditional_edges(r.NODE_EVIDENCE_CHECKER,
                                  lambda state: r.route_after_check(state, max_attempts),
                                  r.CHECK_ROUTES)
    builder.add_edge(r.NODE_EMERGENCY, END)
    builder.add_edge(r.NODE_NEEDS_INFO, END)
    return builder.compile()


graph = build_workflow()


def run_workflow(patient_data: Any) -> "WorkflowResponse":
    """Run the workflow once and return the structured response."""
    final_state = graph.invoke({INPUT_KEY: patient_data})
    return r.build_response(final_state)
