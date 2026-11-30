from conftest import load

workflow = load("03_Orchestrator.workflow")
routing = load("03_Orchestrator.routing")
schemas = load("04_Schemas")
WS = schemas.WorkflowStatus


def test_graph_contains_only_the_input_validator_node():
    nodes = [n for n in workflow.graph.get_graph().nodes if not n.startswith("__")]
    assert nodes == ["input_validator"]


def test_successful_workflow_execution(payload):
    response = workflow.run_workflow(payload)
    assert response.status == WS.VALIDATION_PASSED
    assert response.validation.status == schemas.ValidationStatus.VALID
    assert response.error is None
    assert response.validation.validated_data["demographics"]["age"] == 45


def test_final_state_is_typed_and_complete(payload):
    state = workflow.graph.invoke({"patient_data": payload})
    assert state["workflow_status"] == WS.VALIDATION_PASSED
    assert isinstance(state["validation"], schemas.ValidationReport)
    assert isinstance(state["response"], schemas.WorkflowResponse)
    assert state["patient_data"] == payload  # input is not modified


def test_invalid_input_routes_to_validation_failure(payload):
    payload["laboratory_results"][0]["value"] = "abc"
    response = workflow.run_workflow(payload)
    assert response.status == WS.VALIDATION_FAILED
    assert response.validation.status == schemas.ValidationStatus.INVALID
    assert response.validation.field_errors


def test_incomplete_input_routes_to_validation_failure(payload):
    payload["demographics"]["sex"] = None
    response = workflow.run_workflow(payload)
    assert response.status == WS.VALIDATION_FAILED
    assert response.validation.status == schemas.ValidationStatus.INCOMPLETE


def test_missing_input_key_is_handled(payload):
    state = workflow.graph.invoke({})
    assert state["response"].status == WS.VALIDATION_FAILED


def test_unexpected_agent_error_returns_error_state(payload):
    class FailingAgent:
        def run(self, _):
            raise RuntimeError("synthetic failure")

    graph = workflow.build_workflow(agent=FailingAgent())
    state = graph.invoke({"patient_data": payload})
    response = state["response"]
    assert state["workflow_status"] == WS.ERROR
    assert response.status == WS.ERROR
    assert response.error.node == "input_validator"
    assert response.error.error_type == "RuntimeError"
    assert response.validation is None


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


def test_streaming_reports_the_executed_node(payload):
    updates = [chunk for mode, chunk in workflow.graph.stream(
        {"patient_data": payload}, stream_mode=["updates", "values"]) if mode == "updates"]
    assert [list(u) for u in updates] == [["input_validator"]]


def test_response_is_json_serializable(payload):
    data = workflow.run_workflow(payload).model_dump(mode="json")
    assert data["status"] == "validation_passed"
    assert data["validation"]["is_valid"] is True
