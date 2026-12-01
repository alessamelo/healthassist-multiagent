"""Triage router (R5), report writer, evidence checker and follow-up memory (R6).
All LLM calls use MockLLM."""

from conftest import MockLLM, load

schemas = load("04_Schemas")
prompts = load("02_Agents.prompts")
triage = load("02_Agents.triage_router_agent")
writer = load("02_Agents.report_writer_agent")
checker = load("02_Agents.evidence_checker")
retrieval_agent = load("02_Agents.medical_retrieval_agent")
retrieval = load("05_Services.retrieval_service")
FollowUpAgent = load("02_Agents.follow_up_agent").FollowUpAgent
Route = schemas.Route


def finding(test, system, severity="mild"):
    return schemas.LabFinding(test=test, canonical_test=test.lower(), system=system, value=1,
                              unit="u", flag="high", severity=severity)


def analysis(*findings):
    return schemas.LaboratoryAnalysis(findings=list(findings))


NO_FLAGS = schemas.SafetyScreening()
EVIDENCE = [schemas.EvidenceChunk(source_id="S1", title="T", url="https://x", system="renal",
                                  text="creatinine text")]


# ---------------- Triage router ----------------
def test_rule_route():
    assert triage.rule_based_route(analysis(), NO_FLAGS) == Route.NEEDS_INFO
    assert triage.rule_based_route(analysis(finding("Creatinine", "renal")), NO_FLAGS) == Route.RENAL
    mixed = analysis(finding("Creatinine", "renal"), finding("ALT", "hepatic", "marked"))
    assert triage.rule_based_route(mixed, NO_FLAGS) == Route.HEPATIC
    flags = schemas.SafetyScreening(red_flags=["x"], urgency_level="emergency")
    assert triage.rule_based_route(mixed, flags) == Route.EMERGENCY


def test_router_uses_llm_when_consistent():
    llm = MockLLM(response={"route": "RENAL", "reason": "kidney"})
    result = triage.TriageRouterAgent(llm=llm, use_llm=True).run(
        analysis(finding("Creatinine", "renal")), NO_FLAGS)
    assert result.route == Route.RENAL and result.decided_by == "llm"


def test_router_rejects_inconsistent_llm_answer():
    llm = MockLLM(response={"route": "HEPATIC", "reason": "wrong"})
    result = triage.TriageRouterAgent(llm=llm, use_llm=True).run(
        analysis(finding("Creatinine", "renal")), NO_FLAGS)
    assert result.route == Route.RENAL and result.decided_by == "rule_fallback"
    assert result.llm_route == Route.HEPATIC


def test_red_flag_never_asks_the_llm():
    llm = MockLLM(response={"route": "RENAL", "reason": "x"})
    flags = schemas.SafetyScreening(red_flags=["x"], urgency_level="emergency")
    result = triage.TriageRouterAgent(llm=llm, use_llm=True).run(analysis(), flags)
    assert result.route == Route.EMERGENCY and llm.calls == []


def test_three_prompting_strategies_exist_and_cot_parses():
    assert set(prompts.TRIAGE_PROMPTS) == {"zero_shot", "few_shot", "cot"}
    assert len(prompts.TRIAGE_EXAMPLES) >= 3
    llm = MockLLM(response={"reasoning": "1. no flags...", "route": "NEEDS_INFO", "reason": "x"})
    decision = triage.TriageRouterAgent(llm=llm, strategy="cot").classify("Red flags: none")
    assert decision.route == Route.NEEDS_INFO


# ---------------- Report writer and checker ----------------
def test_report_writer_fills_route_urgency_and_professional():
    llm = MockLLM(response={"summary": "s", "explanations": [
        {"finding": "Creatinine", "explanation": "e", "source_ids": ["S1"]}]})
    report = writer.ReportWriterAgent(llm=llm, use_llm=True).run(
        Route.RENAL, analysis(finding("Creatinine", "renal")), NO_FLAGS, EVIDENCE, {})
    assert report.route == Route.RENAL and report.generated_by == "llm"
    assert "nephrologist" in report.recommendations.recommended_professional
    assert "[S1]" in llm.calls[0]["user"]            # sources are in the prompt


def test_template_report_without_llm():
    report = writer.ReportWriterAgent(use_llm=False).run(
        Route.RENAL, analysis(finding("Creatinine", "renal")), NO_FLAGS, EVIDENCE, {})
    assert report.generated_by == "template"
    assert report.explanations[0].source_ids == ["S1"]


def test_checker_detects_missing_and_unknown_citations():
    report = writer.template_draft([finding("Creatinine", "renal")], EVIDENCE)
    report = writer.to_report(report, Route.RENAL, schemas.Urgency.ROUTINE, "llm")
    assert checker.check_report(report, EVIDENCE, 1).passed
    report.explanations[0].source_ids = ["S7"]
    check = checker.check_report(report, EVIDENCE, 1)
    assert not check.passed and "S7" in check.problems[0]
    assert checker.remove_unsupported(report, EVIDENCE).explanations == []


def test_rule_based_reports():
    flags = schemas.SafetyScreening(red_flags=["Warning symptom reported: seizure"],
                                    urgency_level="emergency")
    assert "seizure" in writer.emergency_report(flags).clinical_integration
    info = writer.needs_info_report(schemas.LaboratoryAnalysis(out_of_scope_tests=["Glucose"]),
                                    NO_FLAGS)
    assert any("Glucose" in m for m in info.recommendations.missing_information)


# ---------------- Retrieval ----------------
def test_knowledge_base_documents_and_splitting():
    docs = retrieval.load_documents()
    assert {d["system"] for d in docs} == {"renal", "hepatic"}
    assert all(d["url"].startswith("https://medlineplus.gov/") for d in docs)
    chunks = retrieval.split_text(docs[0]["text"])
    assert len(chunks) > 1 and all(len(c) < 3 * retrieval.CHUNK_SIZE for c in chunks)


def test_retrieval_agent_builds_query_and_handles_failures():
    seen = {}

    def fake_search(query, system, k):
        seen.update(query=query, system=system)
        return [EVIDENCE[0].model_dump()]

    agent = retrieval_agent.MedicalRetrievalAgent(search_fn=fake_search)
    out = agent.run(analysis(finding("Creatinine", "renal")), "renal", "tired")
    assert out[0].source_id == "S1" and seen["system"] == "renal"
    assert "creatinine high" in seen["query"]

    def broken(*_):
        raise RuntimeError("index missing")
    assert retrieval_agent.MedicalRetrievalAgent(search_fn=broken).run(
        analysis(finding("Creatinine", "renal")), "renal") == []


# ---------------- Follow-up memory ----------------
def test_follow_up_agent_remembers_each_session():
    llm = MockLLM(response="A short answer.")
    agent = FollowUpAgent(llm=llm)
    agent.ask("a", "What is ALT?", {"route": "HEPATIC"})
    agent.ask("a", "And the other value?", {"route": "HEPATIC"})
    agent.ask("b", "Hello?", {"route": "HEPATIC"})
    # system + (question, answer) of turn 1 + new question
    assert llm.calls[1]["n_messages"] == 4
    assert llm.calls[2]["n_messages"] == 2            # session "b" starts empty
    assert len(agent.history("a")) == 4
