"""
Schemas for the laboratory analysis, triage and report steps (Phase 3).

    LabFinding          one interpreted laboratory value    (laboratory_agent)
    LaboratoryAnalysis  all findings of the renal/hepatic branches (laboratory_agent)
    SafetyScreening     red flags + urgency level             (safety_screener)
    TriageDecision      the route chosen by the router        (triage_router_agent)
    EvidenceChunk       one retrieved MedlinePlus passage     (medical_retrieval_agent)
    ReportDraft         what the report-writer LLM returns    (report_writer_agent)
    ClinicalReport      the final structured report           (report_writer_agent)
    EvidenceCheck       result of the citation check          (evidence_checker)

All of them are Pydantic models, so every step returns validated JSON (R9).
Field names of SafetyScreening and ClinicalReport match the report sections of
the frontend (01_Frontend/config.py -> REPORT_SECTIONS).
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Fixed vocabularies
# ---------------------------------------------------------------------------
class Route(str, Enum):
    """The four routes of the triage router (R5)."""
    EMERGENCY = "EMERGENCY"      # a red flag was found -> seek care now
    RENAL = "RENAL"              # abnormal kidney values
    HEPATIC = "HEPATIC"          # abnormal liver values
    NEEDS_INFO = "NEEDS_INFO"    # nothing abnormal in scope, or data is missing


class Urgency(str, Enum):
    EMERGENCY = "emergency"      # go to the emergency department now
    PROMPT = "prompt"            # see a doctor within a few days
    ROUTINE = "routine"          # mention it at the next routine visit


class Flag(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    UNKNOWN = "unknown"          # no reference range or unit not recognized


class Severity(str, Enum):
    NONE = "none"                # inside the reference range
    MILD = "mild"                # outside the range
    MARKED = "marked"            # far outside the range (see laboratory_service)
    CRITICAL = "critical"        # crosses a critical (red-flag) threshold


# ---------------------------------------------------------------------------
# Laboratory analysis
# ---------------------------------------------------------------------------
class LabFinding(BaseModel):
    """One laboratory value after the reference-range tool was applied."""
    test: str = Field(description="Test name as entered by the user.")
    canonical_test: Optional[str] = Field(default=None,
                                          description="Catalog name, e.g. 'creatinine'.")
    system: Optional[str] = Field(default=None, description="'renal', 'hepatic' or None.")
    value: float
    unit: str
    reference_range: Optional[str] = None
    flag: Flag = Flag.UNKNOWN
    severity: Severity = Severity.NONE
    note: Optional[str] = None


class LaboratoryAnalysis(BaseModel):
    """Findings of the renal and hepatic branches of the laboratory agent."""
    agent: str = "laboratory_agent"
    findings: List[LabFinding] = Field(default_factory=list)
    out_of_scope_tests: List[str] = Field(default_factory=list)

    def abnormal(self, system: Optional[str] = None) -> List[LabFinding]:
        """Findings outside the range, optionally only for one system."""
        return [f for f in self.findings if f.severity != Severity.NONE
                and (system is None or f.system == system)]


class SafetyScreening(BaseModel):
    """Red flags (warning symptoms + critical values) and the urgency level."""
    agent: str = "safety_screener"
    urgency_level: Urgency = Urgency.ROUTINE
    red_flags: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Triage router
# ---------------------------------------------------------------------------
class TriageDecision(BaseModel):
    """What the LLM router must return (structured output)."""
    route: Route
    reason: str = Field(description="One short sentence explaining the route.")


class TriageWithReasoning(BaseModel):
    """Chain-of-thought variant: the model writes its reasoning first (experiment E2)."""
    reasoning: str = Field(description="Step-by-step reasoning before the decision.")
    route: Route
    reason: str


class TriageResult(TriageDecision):
    """TriageDecision plus how it was decided (for the trace and experiments)."""
    decided_by: str = Field(description="'rule', 'llm' or 'rule_fallback'.")
    llm_route: Optional[Route] = Field(
        default=None, description="What the LLM proposed before the safety rules.")


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------
class EvidenceChunk(BaseModel):
    """A MedlinePlus passage returned by the retriever."""
    source_id: str = Field(description="Short id used in citations, e.g. 'S1'.")
    title: str
    url: str
    system: str
    text: str
    score: Optional[float] = None


# ---------------------------------------------------------------------------
# Report writer
# ---------------------------------------------------------------------------
class Explanation(BaseModel):
    finding: str = Field(description="The abnormal value being explained.")
    explanation: str = Field(description="What the sources say it can be associated with.")
    source_ids: List[str] = Field(default_factory=list,
                                  description="Ids of the evidence chunks used, e.g. ['S1'].")


class ReportDraft(BaseModel):
    """Exactly what the report-writer LLM must return (kept small on purpose)."""
    summary: str = Field(description="2-3 plain-language sentences about the findings.")
    explanations: List[Explanation] = Field(default_factory=list, max_length=3)
    next_steps: List[str] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)


class Recommendations(BaseModel):
    recommended_professional: str
    next_steps: List[str] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)


class ClinicalReport(BaseModel):
    """Final report = LLM draft + fields filled by code (route, urgency, professional)."""
    agent: str = "report_writer"
    route: Route
    urgency_level: Urgency
    clinical_integration: str = Field(description="Summary of the case.")
    explanations: List[Explanation] = Field(default_factory=list)
    recommendations: Recommendations
    generated_by: str = Field(description="'llm', 'template' or 'rule'.")


# ---------------------------------------------------------------------------
# Evidence checker
# ---------------------------------------------------------------------------
class EvidenceCheck(BaseModel):
    passed: bool
    problems: List[str] = Field(default_factory=list)
    attempt: int = 1
