"""
Report Writer Agent + the two rule-based reports.

    ReportWriterAgent   RENAL / HEPATIC routes. The large LLM writes a report
                        grounded in the retrieved sources (sequential LCEL chain,
                        R3): prompt | llm | JSON parser | Pydantic (ReportDraft).
                        If the LLM is unavailable, a simple template is used.
    emergency_report    EMERGENCY route. Fixed text, no LLM: it must be fast
                        and must never be "creative".
    needs_info_report   NEEDS_INFO route. Fixed text listing what is missing.

Code (not the LLM) fills route, urgency level and recommended professional,
so the model can never change them.
"""

from __future__ import annotations

import importlib
from typing import Any, Dict, List, Optional

from langchain_core.exceptions import OutputParserException
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.runnables import RunnableLambda

_schemas = importlib.import_module("04_Schemas")
ClinicalReport = _schemas.ClinicalReport
Explanation = _schemas.Explanation
Recommendations = _schemas.Recommendations
ReportDraft = _schemas.ReportDraft
Route = _schemas.Route

_ollama = importlib.import_module("05_Services.ollama_service")
REPORT_WRITER_PROMPT = importlib.import_module("02_Agents.prompts").REPORT_WRITER_PROMPT

PROFESSIONALS = {
    Route.EMERGENCY: "Emergency department",
    Route.RENAL: "General practitioner, who may refer you to a nephrologist (kidney specialist)",
    Route.HEPATIC: "General practitioner, who may refer you to a hepatologist or "
                   "gastroenterologist (liver specialist)",
    Route.NEEDS_INFO: "General practitioner",
}


# ---------------------------------------------------------------------------
# Text blocks for the prompt
# ---------------------------------------------------------------------------
def format_patient(data: Dict[str, Any]) -> str:
    demo = data.get("demographics") or {}
    return f"{demo.get('age', 'unknown')}-year-old, sex: {demo.get('sex') or 'not given'}"


def format_symptoms(data: Dict[str, Any]) -> str:
    return (data.get("symptoms") or {}).get("description") or "none reported"


def format_findings(findings) -> str:
    return "\n".join(f"- {f.test}: {f.value:g} {f.unit} ({f.flag.value}, {f.severity.value}; "
                     f"reference {f.reference_range})" for f in findings) or "- none"


def format_sources(evidence) -> str:
    return "\n\n".join(f"[{c.source_id}] {c.title} ({c.url})\n{c.text}"
                       for c in evidence) or "(no sources were retrieved)"


def format_feedback(problems: List[str]) -> str:
    if not problems:
        return ""
    return "\nYOUR PREVIOUS ANSWER HAD THESE PROBLEMS, FIX THEM:\n" + \
        "\n".join(f"- {p}" for p in problems)


def to_report(draft, route, urgency, generated_by: str) -> ClinicalReport:
    """LLM draft + fields decided by code = final report."""
    return ClinicalReport(
        route=route, urgency_level=urgency, generated_by=generated_by,
        clinical_integration=draft.summary, explanations=draft.explanations,
        recommendations=Recommendations(recommended_professional=PROFESSIONALS[route],
                                        next_steps=draft.next_steps,
                                        missing_information=draft.missing_information))


# ---------------------------------------------------------------------------
# LLM report (RENAL / HEPATIC)
# ---------------------------------------------------------------------------
def build_report_chain(llm):
    parser = JsonOutputParser(pydantic_object=ReportDraft)
    prompt = REPORT_WRITER_PROMPT.partial(format_instructions=parser.get_format_instructions())
    return (prompt | llm | parser | RunnableLambda(ReportDraft.model_validate)).with_retry(
        retry_if_exception_type=(OutputParserException, ValueError),
        stop_after_attempt=2, wait_exponential_jitter=False)


def template_draft(findings, evidence) -> ReportDraft:
    """Fallback without LLM: list the values and point to the best source."""
    explanations = []
    for f in findings[:3]:
        name = (f.canonical_test or f.test).replace("_", " ").lower()
        source = next((c for c in evidence if name in c.text.lower()), None)
        if source:
            explanations.append(Explanation(
                finding=f"{f.test} {f.value:g} {f.unit} ({f.flag.value})",
                explanation=f"See '{source.title}' for what a {f.flag.value} value can mean.",
                source_ids=[source.source_id]))
    return ReportDraft(
        summary=f"{len(findings)} value(s) are outside the reference range: "
                + ", ".join(f"{f.test} ({f.flag.value})" for f in findings) + ".",
        explanations=explanations,
        next_steps=["Share these results with your doctor."],
        missing_information=[])


class ReportWriterAgent:
    name = "report_writer"

    def __init__(self, llm: Optional[Any] = None, use_llm: Optional[bool] = None,
                 preset: Optional[str] = None):
        self._llm, self._use_llm, self._preset = llm, use_llm, preset

    def _get_llm(self):
        if self._llm is None:
            self._llm = _ollama.get_chat_model("report_writer", preset=self._preset,
                                               output_schema=ReportDraft.model_json_schema())
        return self._llm

    def run(self, route, analysis, safety, evidence, data: Dict[str, Any],
            feedback: Optional[List[str]] = None) -> ClinicalReport:
        findings = analysis.abnormal(route.value.lower())
        use_llm = self._use_llm if self._use_llm is not None else _ollama.llm_enabled()
        if use_llm:
            try:
                draft = build_report_chain(self._get_llm()).invoke({
                    "route": route.value, "urgency": safety.urgency_level.value,
                    "patient": format_patient(data), "symptoms": format_symptoms(data),
                    "findings": format_findings(findings), "sources": format_sources(evidence),
                    "feedback": format_feedback(feedback or [])})
                return to_report(draft, route, safety.urgency_level, "llm")
            except Exception as exc:  # noqa: BLE001
                if _ollama.classify_llm_error(exc) is None:
                    raise
        return to_report(template_draft(findings, evidence), route, safety.urgency_level,
                         "template")


# ---------------------------------------------------------------------------
# Rule-based reports
# ---------------------------------------------------------------------------
def emergency_report(safety) -> ClinicalReport:
    return ClinicalReport(
        route=Route.EMERGENCY, urgency_level=safety.urgency_level, generated_by="rule",
        clinical_integration="Red flags found: " + "; ".join(safety.red_flags)
                             + ". These need medical attention now.",
        recommendations=Recommendations(
            recommended_professional=PROFESSIONALS[Route.EMERGENCY],
            next_steps=["Go to the nearest emergency department or call your local "
                        "emergency number now.",
                        "Bring these laboratory results with you.",
                        "Do not wait for a routine appointment."]))


def needs_info_report(analysis, safety) -> ClinicalReport:
    missing = [f"{f.test}: {f.note}" for f in analysis.findings if f.flag.value == "unknown"]
    if analysis.out_of_scope_tests:
        missing.append("Not interpreted (only kidney and liver tests are in scope): "
                       + ", ".join(analysis.out_of_scope_tests))
    if not analysis.findings:
        missing.append("Kidney tests (creatinine, BUN, eGFR, potassium, sodium) or liver "
                       "tests (ALT, AST, ALP, bilirubin, albumin).")
    return ClinicalReport(
        route=Route.NEEDS_INFO, urgency_level=safety.urgency_level, generated_by="rule",
        clinical_integration="No kidney or liver value outside its reference range was found, "
                             "so there is nothing to interpret yet.",
        recommendations=Recommendations(
            recommended_professional=PROFESSIONALS[Route.NEEDS_INFO],
            next_steps=["If you have symptoms, talk to your general practitioner.",
                        "Add the missing information below and run the assessment again."],
            missing_information=missing))
