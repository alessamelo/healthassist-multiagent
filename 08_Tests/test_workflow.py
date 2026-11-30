import pytest

from conftest import MockLLM, load

workflow = load("03_Orchestrator.workflow")
routing = load("03_Orchestrator.routing")
schemas = load("04_Schemas")
PatientDataAgent = load("02_Agents.patient_data_agent").PatientDataAgent
WS = schemas.WorkflowStatus


def build(llm_response=None, llm_error=None, **kwargs):
    llm = MockLLM(response=llm_response, error=llm_error)
    return workflow.build_workflow(patient_agent=PatientDataAgent(llm=llm, use_llm=True),
                                   **kwargs), llm


# ---------------- Structure ----------------
def test_graph_nodes_and_edges():
    g = workflow.graph.get_graph()
    nodes = [n for n in g.nodes if not n.startswith("__")]
    assert nodes == ["input_validator", "patient_data_agent"]
    edges = {(e.source, e.target) for e in g.edges}
    assert ("__start__", "input_validator") in edges
    assert ("input_validator", "patient_data_agent") in edges
    assert ("input_validator", "__end__") in edges
    assert ("patient_data_agent", "__end__") in edges


# ---------------- Successful execution ----------------
def test_successful_workflow_runs_both_agents(payload):
    response = workflow.run_workflow(payload)
    assert response.status == WS.PATIENT_DATA_COMPLETED
    assert response.validation.status == schemas.ValidationStatus.VALID
    assert response.patient_summary is not None
    assert response.patient_summary.demographics.age.value == 45
    assert response.error is None


def test_final_state_is_typed_and_complete(payload):
    state = workflow.graph.invoke({"patient_data": payload})
    assert state["workflow_status"] == WS.PATIENT_DATA_COMPLETED
    assert isinstance(state["validation"], schemas.ValidationReport)
    assert isinstance(state["patient_summary"], schemas.PatientSummary)
    assert isinstance(state["response"], schemas.WorkflowResponse)
    assert state["patient_data"] == payload  # input is not modified


def test_workflow_with_mocked_llm_extraction(payload):
    quote = payload["symptoms"]["description"]
    graph, llm = build({"symptoms": [{"name": "symptom", "negated": False,
                                      "source_text": quote}]})
    response = graph.invoke({"patient_data": payload})["response"]
    assert response.status == WS.PATIENT_DATA_COMPLETED
    assert len(llm.calls) == 1
    assert response.patient_summary.symptoms.extraction_status == "completed"
    assert response.patient_summary.llm_used is True


def test_streaming_reports_both_nodes_in_order(payload):
    updates = [chunk for mode, chunk in workflow.graph.stream(
        {"patient_data": payload}, stream_mode=["updates", "values"]) if mode == "updates"]
    assert [list(u) for u in updates] == [["input_validator"], ["patient_data_agent"]]


# ---------------- Validation failure stops the workflow ----------------
def test_invalid_input_stops_before_patient_agent(payload):
    payload["laboratory_results"][0]["value"] = "abc"
    graph, llm = build()
    state = graph.invoke({"patient_data": payload})
    response = state["response"]
    assert response.status == WS.VALIDATION_FAILED
    assert response.validation.status == schemas.ValidationStatus.INVALID
    assert response.patient_summary is None
    assert "patient_summary" not in state
    assert llm.calls == []


def test_incomplete_input_stops_before_patient_agent(payload):
    payload["demographics"]["sex"] = None
    updates = [chunk for mode, chunk in workflow.graph.stream(
        {"patient_data": payload}, stream_mode=["updates", "values"]) if mode == "updates"]
    assert [list(u) for u in updates] == [["input_validator"]]
    final = workflow.run_workflow(payload)
    assert final.status == WS.VALIDATION_FAILED
    assert final.validation.status == schemas.ValidationStatus.INCOMPLETE


def test_missing_input_key_is_handled():
    state = workflow.graph.invoke({})
    assert state["response"].status == WS.VALIDATION_FAILED


# ---------------- Execution errors ----------------
def test_input_validator_error_returns_error_state(payload):
    class FailingAgent:
        def run(self, _):
            raise RuntimeError("synthetic failure")

    graph = workflow.build_workflow(agent=FailingAgent())
    state = graph.invoke({"patient_data": payload})
    response = state["response"]
    assert state["workflow_status"] == WS.ERROR
    assert response.error.node == "input_validator"
    assert response.error.error_type == "RuntimeError"
    assert response.validation is None and response.patient_summary is None


def test_patient_agent_error_returns_error_state_and_keeps_validation(payload):
    class FailingPatientAgent:
        def run(self, _):
            raise KeyError("synthetic failure")

    graph = workflow.build_workflow(patient_agent=FailingPatientAgent())
    state = graph.invoke({"patient_data": payload})
    response = state["response"]
    assert state["workflow_status"] == WS.ERROR
    assert response.status == WS.ERROR
    assert response.error.node == "patient_data_agent"
    assert response.error.error_type == "KeyError"
    assert response.validation.status == schemas.ValidationStatus.VALID
    assert response.patient_summary is None


def test_llm_outage_does_not_fail_the_workflow(payload):
    ollama = load("05_Services.ollama_service")
    graph, _ = build(llm_error=ollama.OllamaUnavailableError("down"))
    response = graph.invoke({"patient_data": payload})["response"]
    assert response.status == WS.PATIENT_DATA_COMPLETED
    assert response.patient_summary.symptoms.extraction_status == "unavailable"


# ---------------- Routing ----------------
def test_route_decisions():
    valid = schemas.ValidationReport(status="valid", message="ok")
    incomplete = schemas.ValidationReport(status="incomplete", message="x")
    invalid = schemas.ValidationReport(status="invalid", message="x")
    err = schemas.WorkflowError(node="input_validator", error_type="E", message="m")
    assert routing.route_after_validation({"validation": valid}) == routing.ROUTE_VALID
    assert routing.route_after_validation({"validation": incomplete}) == routing.ROUTE_INVALID
    assert routing.route_after_validation({"validation": invalid}) == routing.ROUTE_INVALID
    assert routing.route_after_validation({"validation": None, "error": err}) == routing.ROUTE_ERROR
    assert routing.route_after_validation({}) == routing.ROUTE_ERROR
    assert routing.ROUTE_MAP[routing.ROUTE_VALID] == routing.NODE_PATIENT_DATA


def test_workflow_status_values():
    valid = schemas.ValidationReport(status="valid", message="ok")
    assert routing.workflow_status({"validation": valid}) == WS.VALIDATION_PASSED
    summary = PatientDataAgent(use_llm=False).run({
        "demographics": {"age": 30, "sex": "Other"},
        "symptoms": {"description": None, "duration": None, "additional_context": None},
        "medical_history": [], "medications": [], "laboratory_results": []})
    assert routing.workflow_status({"validation": valid, "patient_summary": summary}) \
        == WS.PATIENT_DATA_COMPLETED


def test_response_is_json_serializable(payload):
    data = workflow.run_workflow(payload).model_dump(mode="json")
    assert data["status"] == "patient_data_completed"
    assert data["validation"]["is_valid"] is True
    assert data["patient_summary"]["agent"] == "patient_data_agent"
