"""Follow-up chat with conversation memory (R6): the FollowUpAgent and the
frontend bridge (01_Frontend/services/follow_up_client.py).

The LLM is always mocked; Ollama is not needed."""

import sys

import pytest

from conftest import ROOT, MockLLM, load

follow_up = load("02_Agents.follow_up_agent")
prompts = load("02_Agents.prompts")
schemas = load("04_Schemas")
FollowUpAgent = follow_up.FollowUpAgent
FollowUpError = follow_up.FollowUpError

if str(ROOT / "01_Frontend") not in sys.path:
    sys.path.insert(0, str(ROOT / "01_Frontend"))
from services import follow_up_client as client  # noqa: E402

REPORT = {"route": "RENAL", "urgency_level": "routine",
          "clinical_integration": "Creatinine is above the reference range."}


def workflow_result(with_report: bool = True) -> dict:
    """Plain final state, as the frontend receives it (synthetic values)."""
    state = {
        "patient_data": {"demographics": {"age": 58, "sex": "Male"},
                         "symptoms": {"description": "I feel tired."}},
        "laboratory_analysis": {"findings": [
            {"test": "Creatinine", "value": 2.1, "unit": "mg/dL",
             "reference_range": "0.6-1.3 mg/dL", "flag": "high", "severity": "mild",
             "note": None, "system": "renal", "canonical_test": "creatinine"}],
            "out_of_scope_tests": []},
        "safety_screening": {"urgency_level": "routine", "red_flags": []},
        "triage": {"route": "RENAL", "reason": "Only kidney values are abnormal."},
        "retrieved_evidence": [{"source_id": "S1", "title": "Creatinine test",
                                "url": "https://medlineplus.gov/x", "system": "renal",
                                "text": "LONG SOURCE TEXT", "score": 0.8}],
    }
    if with_report:
        state["final_report"] = REPORT
    return state


# ---------------------------------------------------------------- agent ----
def test_first_question_stores_report_and_answers():
    llm = MockLLM(response="Creatinine is a waste product.")
    agent = FollowUpAgent(llm=llm)
    assert agent.ask("t1", "What is creatinine?", REPORT) == "Creatinine is a waste product."
    assert [m.type for m in agent.history("t1")] == ["human", "ai"]
    assert '"route":"RENAL"' in agent.stored_report("t1")
    assert '"route":"RENAL"' in llm.calls[0]["system"]          # report in the prompt


def test_consecutive_questions_keep_the_conversation():
    llm = MockLLM(response="An answer.")
    agent = FollowUpAgent(llm=llm)
    agent.ask("t1", "What is creatinine?", REPORT)
    agent.ask("t1", "And the other value?")                     # report not resent
    agent.ask("t1", "What should I do next?")
    # system + previous turns + new question
    assert [c["n_messages"] for c in llm.calls] == [2, 4, 6]
    assert [m.content for m in agent.history("t1") if m.type == "human"] == [
        "What is creatinine?", "And the other value?", "What should I do next?"]
    assert '"route":"RENAL"' in llm.calls[2]["system"]          # context kept in state


def test_sessions_are_isolated():
    llm = MockLLM(response="An answer.")
    agent = FollowUpAgent(llm=llm)
    agent.ask("a", "Question A", REPORT)
    agent.ask("b", "Question B", {"route": "HEPATIC"})
    assert llm.calls[1]["n_messages"] == 2                       # b starts empty
    assert [m.content for m in agent.history("a")][0] == "Question A"
    assert [m.content for m in agent.history("b")][0] == "Question B"
    assert "HEPATIC" in agent.stored_report("b") and "HEPATIC" not in agent.stored_report("a")


def test_empty_question_is_rejected():
    agent = FollowUpAgent(llm=MockLLM(response="x"))
    with pytest.raises(FollowUpError) as err:
        agent.ask("t1", "   ", REPORT)
    assert err.value.kind == "empty_question"


def test_missing_context_is_rejected():
    agent = FollowUpAgent(llm=MockLLM(response="x"))
    with pytest.raises(FollowUpError) as err:
        agent.ask("new-thread", "What is ALT?")
    assert err.value.kind == "missing_context"
    assert agent.history("new-thread") == []


def test_ollama_unavailable_is_reported_and_rolled_back():
    agent = FollowUpAgent(llm=MockLLM(error=ConnectionError("connection refused")))
    with pytest.raises(FollowUpError) as err:
        agent.ask("t1", "What is ALT?", REPORT)
    assert err.value.kind == "unavailable"
    assert agent.history("t1") == []          # no unanswered question is kept


def test_empty_llm_answer_is_reported_and_rolled_back():
    llm = MockLLM(response="Fine.")
    agent = FollowUpAgent(llm=llm)
    agent.ask("t1", "First?", REPORT)
    llm.response = "   "
    with pytest.raises(FollowUpError) as err:
        agent.ask("t1", "Second?")
    assert err.value.kind == "failed"
    assert [m.content for m in agent.history("t1")] == ["First?", "Fine."]


def test_disabled_llm_is_reported_without_calling_ollama():
    agent = FollowUpAgent(use_llm=False)
    with pytest.raises(FollowUpError) as err:
        agent.ask("t1", "What is ALT?", REPORT)
    assert err.value.kind == "unavailable"


def test_unexpected_errors_are_not_hidden():
    agent = FollowUpAgent(llm=MockLLM(error=KeyError("bug")))
    with pytest.raises(KeyError):
        agent.ask("t1", "What is ALT?", REPORT)
    assert agent.history("t1") == []


def test_report_context_uses_only_workflow_output():
    context = follow_up.build_report_context(workflow_result())
    assert context["final_report"] == REPORT
    assert context["laboratory_findings"][0]["test"] == "Creatinine"
    assert context["sources"] == [{"source_id": "S1", "title": "Creatinine test",
                                   "url": "https://medlineplus.gov/x"}]
    assert "LONG SOURCE TEXT" not in str(context)                # kept short
    assert context["patient"]["reported_symptoms"] == "I feel tired."


def test_report_context_accepts_pydantic_state():
    state = {"final_report": schemas.ClinicalReport(
        route="RENAL", urgency_level="routine", generated_by="rule",
        clinical_integration="Summary.",
        recommendations=schemas.Recommendations(recommended_professional="GP"))}
    assert follow_up.build_report_context(state)["final_report"]["route"] == "RENAL"


def test_follow_up_prompt_keeps_the_safety_rules():
    system = prompts.FOLLOW_UP_SYSTEM
    assert "Never diagnose" in system and "Never prescribe" in system
    assert "urgency level" in system and "{report}" in system


# ------------------------------------------------------- frontend bridge ----
def test_thread_id_is_reused_across_reruns():
    session = {}
    first = client.conversation_thread(session, "job-1")
    assert client.conversation_thread(session, "job-1") == first   # rerun
    assert client.conversation_thread(session, "job-2") != first   # new report


def test_different_sessions_get_different_threads():
    assert client.conversation_thread({}, "job-1") != client.conversation_thread({}, "job-1")


def test_client_conversation_end_to_end():
    llm = MockLLM(response="An answer.")
    agent = FollowUpAgent(llm=llm)
    session = {}
    thread = client.conversation_thread(session, "job-1")
    for question in ["What is creatinine?", "Is it serious?"]:
        answer, error = client.ask_follow_up(agent, client.conversation_thread(session, "job-1"),
                                             question, workflow_result())
        assert (answer, error) == ("An answer.", None)
    shown = client.history_for_display(agent, thread)
    assert [m["role"] for m in shown] == ["user", "assistant", "user", "assistant"]
    assert shown[2]["content"] == "Is it serious?"
    assert llm.calls[1]["n_messages"] == 4


def test_client_reports_errors_as_messages():
    agent = FollowUpAgent(llm=MockLLM(error=ConnectionError("down")))
    answer, error = client.ask_follow_up(agent, "t1", "What is ALT?", workflow_result())
    assert answer is None and "not available" in error

    answer, error = client.ask_follow_up(agent, "t1", "  ", workflow_result())
    assert answer is None and "type a question" in error

    agent = FollowUpAgent(llm=MockLLM(error=KeyError("bug")))
    answer, error = client.ask_follow_up(agent, "t2", "What is ALT?", workflow_result())
    assert answer is None and error == client.GENERIC_ERROR


def test_client_requires_a_generated_report():
    agent = FollowUpAgent(llm=MockLLM(response="x"))
    answer, error = client.ask_follow_up(agent, "t1", "What is ALT?",
                                         workflow_result(with_report=False))
    assert answer is None and "after a report" in error
