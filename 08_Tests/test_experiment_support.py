"""Experiment support code (experiments/shared): test-set loader, LLM-call
counting through the LangGraph workflow, and the E1 scoring rules.
No real LLM or Ollama call is made."""

import copy

from conftest import MockLLM, load

common = load("experiments.shared.common")
e1 = load("experiments.shared.e1")
workflow = load("03_Orchestrator.workflow")
ReportWriterAgent = load("02_Agents.report_writer_agent").ReportWriterAgent
MedicalRetrievalAgent = load("02_Agents.medical_retrieval_agent").MedicalRetrievalAgent
schemas = load("04_Schemas")


def test_shared_test_set_is_valid_and_covers_all_routes():
    _, cases = common.load_test_set()
    report = common.validate_test_set(cases)
    assert report["valid"] and report["all_routes_covered"] and report["n_cases"] >= 15


def test_live_code_reproduces_expected_routes_and_case_text():
    _, cases = common.load_test_set()
    for case in cases:
        prepared = common.prepare_case(case)
        assert prepared.rule_route == case["expected_route"], case["case_id"]
        assert prepared.case_text == case["triage_case_text"], case["case_id"]


EVIDENCE = [{"source_id": "S1", "title": "t", "url": "u", "system": "renal", "text": "x"}]
BAD = {"summary": "s", "explanations": [{"finding": "Creatinine 2.1", "explanation": "e",
                                         "source_ids": ["S9"]}],
       "next_steps": [], "missing_information": []}
CASE = {"demographics": {"age": 58, "sex": "Male"},
        "symptoms": {"description": "Tired.", "duration": "2 weeks"},
        "medical_history": [], "medications": [],
        "laboratory_results": [{"test": "Creatinine", "value": 2.1, "unit": "mg/dL"}]}


def _graph(limit):
    return workflow.build_workflow(
        retriever=MedicalRetrievalAgent(search_fn=lambda q, s, k: EVIDENCE),
        writer=ReportWriterAgent(llm=MockLLM(response=BAD), use_llm=True),
        max_report_attempts=limit)


def test_callback_counts_real_llm_calls_per_node():
    for limit, expected in ((None, 2), (1, 1)):
        counter = common.LLMCallCounter()
        _graph(limit).invoke({"patient_data": CASE}, config={"callbacks": [counter]})
        assert counter.by_node().get("report_writer") == expected


def test_e1_scoring_rules():
    case = {"expected_abnormal_findings": [
        {"canonical_test": "creatinine", "system": "renal"},
        {"canonical_test": "egfr", "system": "renal"},
        {"canonical_test": "alt", "system": "hepatic"}]}
    draft = schemas.ReportDraft(summary="s", explanations=[
        schemas.Explanation(finding="Creatinine 2.1 mg/dL", explanation="e", source_ids=["S1"]),
        schemas.Explanation(finding="Sodium 140", explanation="e", source_ids=["S1"])])
    agent_mod = load("02_Agents.report_writer_agent")
    report = agent_mod.to_report(draft, schemas.Route.RENAL, schemas.Urgency.ROUTINE, "llm")
    ev = [schemas.EvidenceChunk(**EVIDENCE[0])]
    score = e1.score_report(report, ev, case, "RENAL")
    assert score["citation_valid"] == 1
    assert score["coverage"] == 0.5          # creatinine of {creatinine, egfr}
    assert score["precision"] == 0.5         # sodium is not an expected finding
    assert abs(score["quality_score"] - (1 + 0.5 + 0.5) / 3) < 1e-9
    template = report.model_copy(update={"generated_by": "template"})
    assert e1.score_report(template, ev, case, "RENAL")["quality_score"] == 0.0
