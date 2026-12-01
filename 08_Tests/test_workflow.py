"""LangGraph workflow (R5, R7): structure, the four routes, retry loop, errors.
No real LLM or Ollama call is made (HEALTHASSIST_USE_LLM=0 in conftest)."""

import copy

from conftest import MockLLM, load

workflow = load("03_Orchestrator.workflow")
routing = load("03_Orchestrator.routing")
schemas = load("04_Schemas")
TriageRouterAgent = load("02_Agents.triage_router_agent").TriageRouterAgent
ReportWriterAgent = load("02_Agents.report_writer_agent").ReportWriterAgent
MedicalRetrievalAgent = load("02_Agents.medical_retrieval_agent").MedicalRetrievalAgent
WS = schemas.WorkflowStatus

RENAL_CASE = {
    "demographics": {"age": 58, "sex": "Male"},
    "symptoms": {"description": "Tired and swollen ankles.", "duration": "2 weeks"},
    "medical_history": [], "medications": [],
    "laboratory_results": [{"test": "Creatinine", "value": 2.1, "unit": "mg/dL"}],
}
FAKE_EVIDENCE = [{"source_id": "S1", "title": "Creatinine Test", "url": "https://x/creatinine",
                  "system": "renal", "text": "High creatinine can be a sign of kidney disease."}]
GOOD_DRAFT = {"summary": "Creatinine is high.",
              "explanations": [{"finding": "Creatinine 2.1", "explanation": "Kidney.",
                                "source_ids": ["S1"]}],
              "next_steps": ["Talk to your doctor."], "missing_information": []}


def case(**changes):
    data = copy.deepcopy(RENAL_CASE)
    data.update(changes)
    return data


def nodes_visited(graph, payload):
    return [list(u)[0] for mode, u in graph.stream({"patient_data": payload},
                                                   stream_mode=["updates", "values"])
            if mode == "updates"]


def build(draft=GOOD_DRAFT, evidence=FAKE_EVIDENCE):
    """Graph with a mocked report LLM and a fake retriever."""
    writer_llm = MockLLM(response=draft)
    graph = workflow.build_workflow(
        retriever=MedicalRetrievalAgent(search_fn=lambda q, s, k: evidence),
        writer=ReportWriterAgent(llm=writer_llm, use_llm=True))
    return graph, writer_llm


# ---------------- Structure ----------------
def test_graph_has_all_nodes_and_conditional_edges():
    g = workflow.graph.get_graph()
    nodes = {n for n in g.nodes if not n.startswith("__")}
    assert nodes == {"input_validator", "patient_data_agent", "laboratory_agent",
                     "triage_router", "emergency_report", "renal_retrieval",
                     "hepatic_retrieval", "needs_info_report", "report_writer",
                     "evidence_checker"}
    edges = {(e.source, e.target) for e in g.edges}
    for target in ("emergency_report", "renal_retrieval", "hepatic_retrieval",
                   "needs_info_report"):
        assert ("triage_router", target) in edges          # 4 named routes (R5)
    assert ("evidence_checker", "report_writer") in edges   # retry loop (R7)


# ---------------- The four routes ----------------
def test_renal_route():
    graph, _ = build()
    assert nodes_visited(graph, RENAL_CASE) == [
        "input_validator", "patient_data_agent", "laboratory_agent", "triage_router",
        "renal_retrieval", "report_writer", "evidence_checker"]
    state = graph.invoke({"patient_data": RENAL_CASE})
    assert state["triage"].route == schemas.Route.RENAL
    assert state["final_report"].generated_by == "llm"
    assert state["evidence_check"].passed is True
    assert "response" not in state      # success: the frontend shows the report view


def test_hepatic_route():
    graph, _ = build()
    payload = case(laboratory_results=[{"test": "ALT", "value": 210, "unit": "U/L"}])
    assert "hepatic_retrieval" in nodes_visited(graph, payload)


def test_emergency_route_skips_the_llm():
    graph, llm = build()
    payload = case(symptoms={"description": "I vomited blood today."})
    assert nodes_visited(graph, payload)[-1] == "emergency_report"
    report = graph.invoke({"patient_data": payload})["final_report"]
    assert report.route == schemas.Route.EMERGENCY and report.generated_by == "rule"
    assert llm.calls == []


def test_needs_info_route():
    graph, _ = build()
    payload = case(laboratory_results=[{"test": "Glucose", "value": 99, "unit": "mg/dL"}])
    assert nodes_visited(graph, payload)[-1] == "needs_info_report"


# ---------------- Retry loop ----------------
def test_bad_citation_triggers_one_retry_then_stops():
    bad = copy.deepcopy(GOOD_DRAFT)
    bad["explanations"][0]["source_ids"] = ["S9"]          # does not exist
    graph, llm = build(draft=bad)
    nodes = nodes_visited(graph, RENAL_CASE)
    assert nodes.count("report_writer") == 2 and nodes.count("evidence_checker") == 2
    state = graph.invoke({"patient_data": RENAL_CASE})
    assert state["report_attempts"] == 2
    assert state["final_report"].explanations == []         # unsupported text removed
    assert any("Insufficient evidence" in m
               for m in state["final_report"].recommendations.missing_information)
    assert "FIX THEM" in llm.calls[-1]["user"]              # feedback sent on retry


def test_no_evidence_does_not_retry():
    graph, _ = build(evidence=[])
    assert nodes_visited(graph, RENAL_CASE).count("report_writer") == 1


# ---------------- Validation and errors ----------------
def test_invalid_input_stops_after_validation():
    payload = case(demographics={"age": 58, "sex": None})
    assert nodes_visited(workflow.graph, payload) == ["input_validator"]
    response = workflow.run_workflow(payload)
    assert response.status == WS.VALIDATION_FAILED
    assert response.final_report is None


def test_missing_input_key_is_handled():
    state = workflow.graph.invoke({})
    assert state["response"].status == WS.VALIDATION_FAILED


def test_node_error_becomes_error_state_and_stops():
    class FailingLabAgent:
        def run(self, _):
            raise RuntimeError("synthetic failure")

    graph = workflow.build_workflow(lab_agent=FailingLabAgent())
    state = graph.invoke({"patient_data": RENAL_CASE})
    assert state["error"].node == "laboratory_agent"
    assert state["response"].status == WS.ERROR
    assert "final_report" not in state


def test_without_llm_the_workflow_still_completes():
    """Ollama off: router uses rules, writer uses the template."""
    response = workflow.run_workflow(RENAL_CASE)
    assert response.status == WS.REPORT_COMPLETED
    assert response.triage.decided_by == "rule_fallback"
    assert response.final_report.generated_by == "template"


def test_response_is_json_serializable():
    data = workflow.run_workflow(RENAL_CASE).model_dump(mode="json")
    assert data["status"] == "report_completed"
    assert data["final_report"]["route"] == "RENAL"
    assert data["laboratory_analysis"]["findings"][0]["flag"] == "high"


def test_route_after_check():
    check = schemas.EvidenceCheck(passed=False, problems=["x"])
    state = {"evidence_check": check, "retrieved_evidence": [1], "report_attempts": 1}
    assert routing.route_after_check(state) == "retry"
    assert routing.route_after_check({**state, "report_attempts": 2}) == "done"
    assert routing.route_after_check({**state, "retrieved_evidence": []}) == "done"
