"""
Output schema of the Patient Data Agent (Phase 2).

Every piece of information carries its provenance so that patient-provided
data is never confused with machine-produced content:

    reported   Value entered by the user, preserved as written.
    extracted  Value taken from the user's own text (by a rule or by the LLM).
               `source_text` holds the exact supporting excerpt.
    inferred   Value derived deterministically from reported data by a
               documented rule (see `rule`). Never produced by the LLM.

The summary contains no diagnoses, interpretations or clinical conclusions.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Literal, Optional, Union

from pydantic import BaseModel, Field

from .report_schema import AgentOutput


class Provenance(str, Enum):
    REPORTED = "reported"
    EXTRACTED = "extracted"
    INFERRED = "inferred"


class ExtractionMethod(str, Enum):
    VERBATIM = "verbatim"   # copied from the submission
    RULE = "rule"           # deterministic rule / pattern
    LLM = "llm"             # local language model (Ollama)


class SourcedValue(BaseModel):
    """A value together with where it came from."""

    value: Union[str, int, float, bool]
    provenance: Provenance
    method: ExtractionMethod
    source_field: str = Field(description="Submission field the value comes from.")
    source_text: Optional[str] = Field(
        default=None, description="Exact excerpt of the submission supporting the value.")
    rule: Optional[str] = Field(
        default=None, description="Rule applied, for inferred or rule-extracted values.")


class DemographicsSummary(BaseModel):
    age: Optional[SourcedValue] = None
    sex: Optional[SourcedValue] = None
    age_group: Optional[SourcedValue] = None


class SymptomMention(BaseModel):
    """Raw symptom item as produced by the LLM (before verification)."""

    name: str = Field(min_length=1, description="Short label using the patient's wording.")
    body_site: Optional[str] = Field(default=None, description="Only if stated in the text.")
    severity: Optional[str] = Field(default=None, description="Only if stated in the text.")
    timing: Optional[str] = Field(default=None, description="Only if stated in the text.")
    negated: bool = Field(default=False,
                          description="True only if the text says the symptom is absent.")
    source_text: str = Field(min_length=1,
                             description="Exact words from the text mentioning the symptom.")


class SymptomExtractionOutput(BaseModel):
    """JSON object the symptom extraction prompt must return."""

    symptoms: List[SymptomMention] = Field(default_factory=list)


class ExtractedSymptom(BaseModel):
    """A symptom mentioned in the user's description (LLM extraction)."""

    name: str = Field(description="Short label of the symptom as mentioned.")
    body_site: Optional[str] = None
    severity: Optional[str] = None
    timing: Optional[str] = None
    negated: bool = Field(default=False,
                          description="True when the text states the symptom is absent.")
    source_text: str = Field(description="Exact excerpt of the description.")
    provenance: Literal[Provenance.EXTRACTED] = Provenance.EXTRACTED
    method: Literal[ExtractionMethod.LLM] = ExtractionMethod.LLM


SymptomExtractionStatus = Literal[
    "completed",      # LLM extraction ran and its output was verified
    "not_needed",     # no free-text description to structure
    "disabled",       # LLM use disabled by configuration
    "unavailable",    # Ollama could not be reached
    "failed",         # Ollama answered but the output was unusable
]


class SymptomSummary(BaseModel):
    reported_description: Optional[SourcedValue] = None
    duration: Optional[SourcedValue] = None
    additional_context: Optional[SourcedValue] = None
    extracted_symptoms: List[ExtractedSymptom] = Field(default_factory=list)
    extraction_status: SymptomExtractionStatus = "not_needed"
    extraction_note: Optional[str] = None


class MedicalHistoryItem(BaseModel):
    condition: SourcedValue


class MedicationItem(BaseModel):
    reported: SourcedValue = Field(description="Entry exactly as reported.")
    name: Optional[SourcedValue] = None
    dose: Optional[SourcedValue] = None
    dose_unit: Optional[SourcedValue] = None
    frequency: Optional[SourcedValue] = None


class DataGap(BaseModel):
    """Missing or incomplete information (completeness only, no clinical meaning)."""

    field: str
    label: str
    message: str
    importance: Literal["recommended", "informational"]


class PatientSummary(AgentOutput):
    """Structured clinical context produced by the Patient Data Agent."""

    agent: str = "patient_data_agent"
    demographics: DemographicsSummary
    symptoms: SymptomSummary
    medical_history: List[MedicalHistoryItem] = Field(default_factory=list)
    medications: List[MedicationItem] = Field(default_factory=list)
    laboratory_results_received: int = Field(
        default=0, description="Number of laboratory results passed on for later analysis.")
    data_gaps: List[DataGap] = Field(default_factory=list)
    summary_text: str = Field(
        description="Plain summary built only from reported values (template, not LLM).")
    llm_used: bool = False
    llm_model: Optional[str] = None
    processing_notes: List[str] = Field(default_factory=list)
