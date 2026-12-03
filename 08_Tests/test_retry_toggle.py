"""Configurable reflection/retry loop (experiment E3).

build_workflow(max_report_attempts=...) must keep the production behaviour by
default and disable the retry when set to 1. No real LLM is called.
"""

import copy

import pytest

from conftest import MockLLM, load

workflow = load("03_Orchestrator.workflow")
routing = load("03_Orchestrator.routing")
schemas = load("04_Schemas")
ReportWriterAgent = load("02_Agents.report_writer_agent").ReportWriterAgent
MedicalRetrievalAgent = load("02_Agents.medical_retrieval_agent").MedicalRetrievalAgent

RENAL_CASE = {
    "demographics": {"age": 58, "sex": "Male"},
    "symptoms": {"description": "Tired and swollen ankles.", "duration": "2 weeks"},
    "medical_history": [], "medications": [],
    "laboratory_results": [{"test": "Creatinine", "value": 2.1, "unit": "mg/dL"}],
}
EVIDENCE = [{"source_id": "S1", "title": "Creatinine Test", "url": "https://x/creatinine",
             "system": "renal", "text": "High creatinine can be a sign of kidney disease."}]
GOOD = {"summary": "Creatinine is high.",
        "explanations": [{"finding": "Creatinine 2.1", "explanation": "Kidney.",
                          "source_ids": ["S1"]}],
        "next_steps": ["Talk to your doctor."], "missing_information": []}
BAD = copy.deepcopy(GOOD)
BAD["explanations"][0]["source_ids"] = ["S9"]          # unknown source id


def build(draft, **kwargs):
    llm = MockLLM(response=draft)
    graph = workflow.build_workflow(
        retriever=MedicalRetrievalAgent(search_fn=lambda q, s, k: EVIDENCE),
        writer=ReportWriterAgent(llm=llm, use_llm=True), **kwargs)
    return graph, llm


def visited(graph):
    return [list(u)[0] for mode, u in graph.stream({"patient_data": RENAL_CASE},
                                                   stream_mode=["updates", "values"])
            if mode == "updates"]


def test_default_keeps_production_retry():
    graph, _ = build(BAD)
    assert visited(graph).count("report_writer") == 2


def test_explicit_production_value_is_identical_to_default():
    graph, _ = build(BAD, max_report_attempts=2)
    assert visited(graph).count("report_writer") == 2


def test_retry_disabled_runs_writer_once_and_still_prunes():
    graph, llm = build(BAD, max_report_attempts=1)
    nodes = visited(graph)
    assert nodes.count("report_writer") == 1 and nodes.count("evidence_checker") == 1
    state = graph.invoke({"patient_data": RENAL_CASE})
    assert state["report_attempts"] == 1
    assert state["evidence_check"].passed is False
    # The last-resort pruning still runs when no retry is allowed.
    assert state["final_report"].explanations == []
    assert all("FIX THEM" not in c["user"] for c in llm.calls)


def test_retry_disabled_does_not_change_passing_reports():
    graph, _ = build(GOOD, max_report_attempts=1)
    state = graph.invoke({"patient_data": RENAL_CASE})
    assert state["evidence_check"].passed is True
    assert len(state["final_report"].explanations) == 1


def test_invalid_max_attempts_rejected():
    with pytest.raises(ValueError):
        workflow.build_workflow(max_report_attempts=0)


def test_should_retry_default_matches_constant():
    check = schemas.EvidenceCheck(passed=False, problems=["x"], attempt=1)
    state = {"evidence_check": check, "retrieved_evidence": [object()], "report_attempts": 1}
    assert routing.should_retry(state) is True
    assert routing.should_retry(state, max_attempts=1) is False
    assert routing.route_after_check(state, 1) == "done"
