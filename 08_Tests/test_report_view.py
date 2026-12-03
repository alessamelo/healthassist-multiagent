"""Readable report view (01_Frontend/components/report_sections.py and
report_view.py) and the laboratory name/unit fixes.

All data is synthetic. The section builders return HTML strings, so they are
tested without a browser; the full page is rendered with Streamlit's AppTest
(no Ollama: the follow-up agent uses a mocked LLM)."""

import copy
import sys

from conftest import ROOT, load

if str(ROOT / "01_Frontend") not in sys.path:
    sys.path.insert(0, str(ROOT / "01_Frontend"))
from components import report_sections as sections  # noqa: E402

lab = load("05_Services.laboratory_service")

STATE = {
    "patient_data": {"demographics": {"age": 25, "sex": "Male"},
                     "symptoms": {"description": "Tired, no fever.", "duration": "4 days"},
                     "medical_history": [], "medications": []},
    "validation": {"status": "valid", "message": "The submitted information passed validation."},
    "patient_summary": {
        "demographics": {"age": {"value": 25}, "sex": {"value": "Male"},
                         "age_group": {"value": "adult"}},
        "symptoms": {"reported_description": {"value": "Tired, no fever."},
                     "duration": {"value": "4 days"},
                     "extracted_symptoms": [
                         {"name": "tired", "negated": False, "source_text": "Tired"},
                         {"name": "fever", "negated": True, "source_text": "no fever"}]},
        "medical_history": [], "medications": [],
        "data_gaps": [{"message": "No current medications were entered."}],
        "llm_model": "qwen2.5:3b"},
    "laboratory_analysis": {
        "findings": [
            {"test": "Serum creatinine", "value": 2.1, "unit": "mg/dL",
             "reference_range": "0.6-1.3 mg/dL", "flag": "high", "severity": "mild"},
            {"test": "Potassium", "value": 4.1, "unit": "mmol/L",
             "reference_range": "3.7-5.2 mmol/L", "flag": "normal", "severity": "none"},
            {"test": "Albumin", "value": 4, "unit": "mmol", "flag": "unknown",
             "severity": "none", "note": "Unit 'mmol' not recognized for this test."}],
        "out_of_scope_tests": ["Glucose"]},
    "safety_screening": {"urgency_level": "routine", "red_flags": []},
    "triage": {"route": "RENAL", "decided_by": "rule_fallback", "llm_route": "HEPATIC",
               "reason": "LLM proposed HEPATIC, which does not match the lab findings."},
    "retrieved_evidence": [
        {"source_id": "S1", "title": "Creatinine Test", "url": "https://medlineplus.gov/a",
         "system": "renal", "text": "First paragraph.\n\nSecond paragraph.", "score": 0.75},
        {"source_id": "S2", "title": "Kidney Failure", "url": "https://medlineplus.gov/b",
         "system": "renal", "text": "Other text.", "score": 0.7}],
    "final_report": {
        "route": "RENAL", "urgency_level": "routine", "generated_by": "llm",
        "clinical_integration": "Creatinine is above the reference range.",
        "explanations": [{"finding": "Serum creatinine 2.1 mg/dL",
                          "explanation": "Can be associated with reduced kidney function.",
                          "source_ids": ["S1", "S9"]}],
        "recommendations": {"recommended_professional": "General practitioner",
                            "next_steps": ["Share these results with your doctor."],
                            "missing_information": ["Previous creatinine results"]}},
    "report_attempts": 1,
    "evidence_check": {"passed": True, "problems": [], "attempt": 1},
}


def state():
    return copy.deepcopy(STATE)


def no_blank_lines(*parts):
    """A blank line would end the HTML block in Streamlit's Markdown."""
    return all("\n\n" not in p for p in parts)


# ------------------------------------------------------------ sections ----
def test_overview_shows_urgency_in_plain_language():
    out = sections.overview_html(state())
    assert "Routine" in out and "next regular appointment" in out
    assert "Kidney (renal) values" in out
    assert "1 <span class=\"ha-ov-of\">of 3</span>" in out          # high creatinine only
    assert "General practitioner" in out and "Warning signs" not in out


def test_overview_lists_red_flags_for_emergencies():
    data = state()
    data["final_report"].update(route="EMERGENCY", urgency_level="emergency")
    data["safety_screening"] = {"urgency_level": "emergency",
                                "red_flags": ["Warning symptom reported: chest pain"]}
    out = sections.overview_html(data)
    assert "Emergency" in out and "Seek emergency care now." in out
    assert "chest pain" in out and "ha-tone-danger" in out


def test_explanations_link_their_sources():
    out = sections.explanations_html(state())
    assert "S1 &middot; Creatinine Test" in out and 'href="https://medlineplus.gov/a"' in out
    assert '<span class="ha-chip">S9</span>' in out                  # unknown id: no link


def test_recommendations_and_lab_table():
    rec = sections.recommendations_html(state())
    assert "General practitioner" in rec and "<ol" in rec and "Previous creatinine" in rec
    table = sections.lab_table_html(state())
    assert "ha-status-high" in table and "ha-status-normal" in table
    assert "Not interpreted" in table and "Glucose" in table
    assert "Unit &#x27;mmol&#x27; not recognized" in table


def test_sources_show_citation_use_and_passages():
    out = sections.sources_html(state())
    assert "cited for: Serum creatinine 2.1 mg/dL" in out
    assert "not cited in the report" in out
    assert "<p>First paragraph.</p><p>Second paragraph.</p>" in out


def test_patient_information_and_workflow():
    patient = sections.patient_html(state())
    assert "adult" in patient and "Absent" in patient and "Present" in patient
    assert "No current medications were entered." in patient
    workflow = sections.workflow_html(state())
    assert "proposed HEPATIC; it was rejected" in workflow
    assert "All citations point to retrieved sources" in workflow


def test_user_text_is_escaped_and_markup_is_markdown_safe():
    data = state()
    data["final_report"]["clinical_integration"] = "<script>alert(1)</script>"
    data["laboratory_analysis"]["findings"][0]["test"] = "<b>x</b>"
    parts = [sections.overview_html(data), sections.lab_table_html(data),
             sections.explanations_html(data), sections.recommendations_html(data),
             sections.sources_html(data), sections.patient_html(data),
             sections.workflow_html(data)]
    assert "<script>" not in "".join(parts) and "<b>x</b>" not in "".join(parts)
    assert no_blank_lines(*parts)


def test_missing_parts_are_not_invented():
    data = {"final_report": {"route": "NEEDS_INFO", "urgency_level": "routine",
                             "clinical_integration": "Nothing to interpret.",
                             "explanations": [],
                             "recommendations": {"recommended_professional": "GP"}}}
    assert "No sources were retrieved" in sections.sources_html(data)
    assert "No kidney or liver values were interpreted" in sections.lab_table_html(data)
    assert "Not provided" in sections.patient_html(data)


# ------------------------------------------------------- full page ----
def _app(result_json: str):
    import json
    import sys as _sys
    _sys.path[:0] = [ROOT_STR + "/01_Frontend", ROOT_STR, ROOT_STR + "/08_Tests"]
    import streamlit as st
    from conftest import MockLLM
    import components.follow_up_chat as chat
    from services import follow_up_client as client

    @st.cache_resource
    def agent():
        return client.load_follow_up_module().FollowUpAgent(llm=MockLLM(response="Answer."))
    chat._shared_agent = agent
    from components.report_view import render_report
    result = json.loads(RESULT)
    render_report(result, result.get("patient_data") or {}, 1.0,
                  on_new=lambda: None, on_edit=lambda: None, report_id="job-1")


def _run(result):
    import inspect
    import json

    from streamlit.testing.v1 import AppTest
    source = (f"ROOT_STR = {str(ROOT)!r}\nRESULT = {json.dumps(json.dumps(result))}\n"
              + inspect.getsource(_app) + "\n_app(None)\n")
    return AppTest.from_string(source, default_timeout=30).run()


def test_report_page_has_tabs_and_follow_up_chat():
    at = _run(state())
    assert not at.exception
    assert [t.label for t in at.tabs] == [
        "Results and recommendations", "Laboratory values", "Medical sources",
        "Patient information", "How this report was made"]
    assert len(at.chat_input) == 1
    at.chat_input[0].set_value("What is creatinine?").run()
    at.chat_input[0].set_value("And the other value?").run()
    assert [m.name for m in at.chat_message] == ["user", "assistant", "user", "assistant"]
    at.run()                                                         # plain rerun
    assert len(at.chat_message) == 4                                 # no duplicates


def test_output_without_final_report_uses_generic_layout():
    data = state()
    data.pop("final_report")
    at = _run(data)
    assert not at.exception and len(at.tabs) == 0


# ------------------------------------------------- laboratory names ----
def test_test_names_with_abbreviation_in_parentheses_are_recognized():
    assert lab.find_test("Estimated GFR (eGFR)") == "egfr"
    assert lab.find_test("Potassium (K)") == "potassium"
    assert lab.find_test("Serum creatinine") == "creatinine"
    assert lab.find_test("Glucose") is None


def test_egfr_in_ml_min_is_interpreted():
    out = lab.check_reference_range.invoke(
        {"test": "Estimated GFR (eGFR)", "value": 38, "unit": "mL/min"})
    assert (out["flag"], out["severity"]) == ("low", "mild")
