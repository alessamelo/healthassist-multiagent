"""
Patient Data Agent.

Receives the VALIDATED submission (ValidationReport.validated_data) and
organizes it into a structured clinical context (PatientSummary):

  1. demographics      - reported age/sex, plus a rule-based age group (inferred)
  2. symptoms          - reported text preserved verbatim; optional structured
                         symptoms extracted by the local LLM (Ollama)
  3. medical history   - reported entries preserved verbatim
  4. medications       - reported entries, with name/dose/frequency extracted
                         by deterministic patterns when present
  5. data gaps         - missing or incomplete information (completeness only)
  6. summary text      - template built exclusively from reported values

LLM use is limited to structuring the free-text symptom description, and only
when such a description exists. It runs as a sequential LCEL chain:

    SYMPTOM_EXTRACTION_PROMPT (few-shot) | ChatOllama | JsonOutputParser | verifier

Every LLM item must be schema-valid (SymptomMention) and quote an excerpt that
is present in the user's text; items that cannot be verified are discarded.
If Ollama is unavailable, the agent still completes without structured symptoms.

Out of scope: laboratory analysis, evidence retrieval, safety screening,
diagnosis or any clinical conclusion.
"""

from __future__ import annotations

import importlib
import os
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.exceptions import OutputParserException
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.runnables import Runnable, RunnableLambda, RunnablePassthrough
from pydantic import ValidationError

_schemas = importlib.import_module("04_Schemas")
PatientSubmission = _schemas.PatientSubmission
PatientSummary = _schemas.PatientSummary
DemographicsSummary = _schemas.DemographicsSummary
SymptomSummary = _schemas.SymptomSummary
ExtractedSymptom = _schemas.ExtractedSymptom
MedicalHistoryItem = _schemas.MedicalHistoryItem
MedicationItem = _schemas.MedicationItem
DataGap = _schemas.DataGap
SourcedValue = _schemas.SourcedValue
Provenance = _schemas.Provenance
ExtractionMethod = _schemas.ExtractionMethod
SymptomMention = _schemas.SymptomMention
SymptomExtractionOutput = _schemas.SymptomExtractionOutput

_ollama = importlib.import_module("05_Services.ollama_service")
get_chat_model = _ollama.get_chat_model
classify_llm_error = _ollama.classify_llm_error

SYMPTOM_EXTRACTION_PROMPT = importlib.import_module("02_Agents.prompts").SYMPTOM_EXTRACTION_PROMPT

USE_LLM_ENV = "HEALTHASSIST_USE_LLM"
LLM_NODE = "symptom_extraction"


# ---------------------------------------------------------------------------
# RULES
# ---------------------------------------------------------------------------
AGE_GROUP_RULE = "age < 18: pediatric; 18-64: adult; >= 65: older adult"


def age_group(age: int) -> str:
    if age < 18:
        return "pediatric"
    if age < 65:
        return "adult"
    return "older adult"


DOSE_RE = re.compile(
    r"(?P<dose>\d+(?:[.,]\d+)?)\s*(?P<unit>mcg|µg|ug|mg|g|ml|iu|ui|units?|%)(?![a-z])",
    re.IGNORECASE,
)
FREQUENCY_RE = re.compile(
    r"\b(?:"
    r"(?:once|twice|three times|four times)\s+(?:a\s+|per\s+)?(?:day|daily|week|weekly)"
    r"|every\s+\d+\s*(?:hours?|hrs?|h|days?)"
    r"|q\d+h|qd|bid|tid|qid|qhs|prn"
    r"|daily|nightly|weekly|at night|at bedtime|as needed|in the morning"
    r")\b",
    re.IGNORECASE,
)
DOSE_RULE = "number followed by a dose unit (mg, mcg, g, mL, IU, units, %)"
FREQUENCY_RULE = "known frequency expression (e.g. 'twice daily', 'every 8 hours', 'bid')"
NAME_RULE = "text preceding the dose"

MAX_EXTRACTED_SYMPTOMS = 25


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------
def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[^\w%/.\- ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip(" .-")


def _appears_in(fragment: Optional[str], source: str) -> bool:
    """True when `fragment` occurs in `source` as whole words (case- and
    punctuation-insensitive). 'head' does NOT match inside 'headache'."""
    if not fragment or not fragment.strip():
        return False
    needle = _normalize(fragment)
    if not needle:
        return False
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", _normalize(source)) is not None


def _reported(value, field: str) -> SourcedValue:
    return SourcedValue(value=value, provenance=Provenance.REPORTED,
                        method=ExtractionMethod.VERBATIM, source_field=field,
                        source_text=value if isinstance(value, str) else None)


def _rule_extracted(value, field: str, source_text: str, rule: str) -> SourcedValue:
    return SourcedValue(value=value, provenance=Provenance.EXTRACTED,
                        method=ExtractionMethod.RULE, source_field=field,
                        source_text=source_text, rule=rule)


def parse_medication(entry: str, field: str) -> MedicationItem:
    """Split a medication entry into name / dose / unit / frequency when the
    patterns are explicitly present. Nothing is guessed."""
    item = MedicationItem(reported=_reported(entry, field))

    dose_match = DOSE_RE.search(entry)
    if dose_match:
        dose_text = dose_match.group("dose")
        item.dose = _rule_extracted(float(dose_text.replace(",", ".")), field,
                                    dose_match.group(0), DOSE_RULE)
        item.dose_unit = _rule_extracted(dose_match.group("unit"), field,
                                         dose_match.group(0), DOSE_RULE)
        name = entry[: dose_match.start()].strip(" ,;:-")
        if name:
            item.name = _rule_extracted(name, field, name, NAME_RULE)

    freq_match = FREQUENCY_RE.search(entry)
    if freq_match:
        item.frequency = _rule_extracted(freq_match.group(0), field,
                                         freq_match.group(0), FREQUENCY_RULE)
    return item


# ---------------------------------------------------------------------------
# SYMPTOM EXTRACTION CHAIN (LCEL)
# ---------------------------------------------------------------------------
def verify_symptoms(raw: Any, description: str) -> Dict[str, Any]:
    """Verifier step: keep only schema-valid items whose quoted excerpt is in
    the user's text; drop optional attributes that are not in the text."""
    notes: List[str] = []
    candidates = raw.get("symptoms") if isinstance(raw, dict) else None
    if not isinstance(candidates, list):
        notes.append("LLM output did not contain a 'symptoms' list.")
        return {"items": [], "discarded": 0, "notes": notes}

    kept: List[ExtractedSymptom] = []
    discarded = 0
    seen = set()
    for item in candidates[:MAX_EXTRACTED_SYMPTOMS]:
        try:
            mention = SymptomMention.model_validate(item)
        except ValidationError:
            discarded += 1
            continue
        if not _appears_in(mention.source_text, description):
            discarded += 1
            continue
        attrs = {}
        for key in ("body_site", "severity", "timing"):
            value = getattr(mention, key)
            if value is None or not value.strip():
                continue
            if _appears_in(value, description):
                attrs[key] = value.strip()
            else:
                notes.append(f"Removed {key} '{value}' for '{mention.name}': "
                             "not found in the text.")
        dedupe_key = (_normalize(mention.name), _normalize(mention.source_text))
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        kept.append(ExtractedSymptom(name=mention.name.strip(), negated=mention.negated,
                                     source_text=mention.source_text.strip(), **attrs))
    return {"items": kept, "discarded": discarded, "notes": notes}


def build_symptom_extraction_chain(llm) -> Runnable:
    """prompt | llm | parser (retried once on unparsable output) | verifier.

    Input:  {"description": str}
    Output: {"items": [ExtractedSymptom], "discarded": int, "notes": [str]}
    """
    parser = JsonOutputParser(pydantic_object=SymptomExtractionOutput)
    prompt = SYMPTOM_EXTRACTION_PROMPT.partial(
        format_instructions=parser.get_format_instructions())
    extract = (prompt | llm | parser).with_retry(
        retry_if_exception_type=(OutputParserException,),
        stop_after_attempt=2, wait_exponential_jitter=False)
    return (RunnablePassthrough.assign(raw=extract)
            | RunnableLambda(lambda x: verify_symptoms(x["raw"], x["description"])))


# ---------------------------------------------------------------------------
# AGENT
# ---------------------------------------------------------------------------
class PatientDataAgent:
    """Organizes validated patient data. Produces no clinical conclusions."""

    name = "patient_data_agent"

    def __init__(self, llm: Optional[Any] = None, use_llm: Optional[bool] = None,
                 preset: Optional[str] = None):
        """
        llm:     a LangChain chat model; defaults to ChatOllama configured for
                 the "symptom_extraction" node (05_Services/llm_config.py).
        use_llm: force LLM use on/off; defaults to HEALTHASSIST_USE_LLM.
        preset:  override the node's inference preset (experiment E1).
        """
        self._llm = llm
        self._use_llm = use_llm
        self._preset = preset

    # -- configuration ------------------------------------------------------
    def _llm_enabled(self) -> bool:
        if self._use_llm is not None:
            return self._use_llm
        return os.getenv(USE_LLM_ENV, "1").strip().lower() not in ("0", "false", "no", "off")

    def _get_llm(self):
        if self._llm is None:
            self._llm = get_chat_model(
                LLM_NODE, preset=self._preset,
                output_schema=SymptomExtractionOutput.model_json_schema())
        return self._llm

    # -- main ---------------------------------------------------------------
    def run(self, validated_data: Dict[str, Any]) -> "PatientSummary":
        if not isinstance(validated_data, dict):
            raise ValueError("The Patient Data Agent requires validated data (a dict).")
        # Re-parse with the schema: the agent only works on schema-conformant data.
        data = PatientSubmission.model_validate(validated_data)

        notes: List[str] = []
        demographics = self._demographics(data)
        symptoms, llm_used = self._symptoms(data, notes)
        history = [MedicalHistoryItem(condition=_reported(entry, f"medical_history[{i}]"))
                   for i, entry in enumerate(data.medical_history)]
        medications = [parse_medication(entry, f"medications[{i}]")
                       for i, entry in enumerate(data.medications)]

        return PatientSummary(
            demographics=demographics,
            symptoms=symptoms,
            medical_history=history,
            medications=medications,
            laboratory_results_received=len(data.laboratory_results),
            data_gaps=self._data_gaps(data, medications),
            summary_text=self._summary_text(data),
            llm_used=llm_used,
            llm_model=getattr(self._llm, "model", None) if llm_used else None,
            processing_notes=notes,
        )

    # -- sections -----------------------------------------------------------
    @staticmethod
    def _demographics(data) -> "DemographicsSummary":
        demo = DemographicsSummary()
        if data.demographics.age is not None:
            demo.age = _reported(data.demographics.age, "demographics.age")
            demo.age_group = SourcedValue(
                value=age_group(data.demographics.age), provenance=Provenance.INFERRED,
                method=ExtractionMethod.RULE, source_field="demographics.age",
                rule=AGE_GROUP_RULE)
        if data.demographics.sex is not None:
            demo.sex = _reported(data.demographics.sex, "demographics.sex")
        return demo

    def _symptoms(self, data, notes: List[str]) -> Tuple["SymptomSummary", bool]:
        s = data.symptoms
        summary = SymptomSummary(
            reported_description=_reported(s.description, "symptoms.description")
            if s.description else None,
            duration=_reported(s.duration, "symptoms.duration") if s.duration else None,
            additional_context=_reported(s.additional_context, "symptoms.additional_context")
            if s.additional_context else None,
        )

        if not s.description:
            summary.extraction_status = "not_needed"
            summary.extraction_note = "No symptom description to structure."
            return summary, False

        if not self._llm_enabled():
            summary.extraction_status = "disabled"
            summary.extraction_note = ("Structured symptom extraction is disabled. "
                                       "The reported description is preserved verbatim.")
            return summary, False

        chain = build_symptom_extraction_chain(self._get_llm())
        try:
            result = chain.invoke({"description": s.description})
        except Exception as exc:  # noqa: BLE001 - classified below
            outcome = classify_llm_error(exc)
            if outcome is None:
                raise
            notes.append(f"{type(exc).__name__}: {exc}")
            summary.extraction_status = outcome
            summary.extraction_note = (
                "The local language model is not available, so symptoms were not "
                "structured." if outcome == "unavailable" else
                "The language model output could not be used."
            ) + " The reported description is preserved verbatim."
            return summary, False

        items, discarded = result["items"], result["discarded"]
        notes.extend(result["notes"])
        summary.extracted_symptoms = items
        summary.extraction_status = "completed"
        summary.extraction_note = (
            f"{len(items)} symptom mention(s) extracted from the reported description."
            + (f" {discarded} unverifiable item(s) were discarded." if discarded else ""))
        return summary, True

    @staticmethod
    def _data_gaps(data, medications: List["MedicationItem"]) -> List["DataGap"]:
        gaps: List[DataGap] = []
        s = data.symptoms
        if not s.description:
            gaps.append(DataGap(
                field="symptoms.description", label="Symptom description",
                importance="recommended",
                message="No symptom description was provided."))
        elif not s.duration:
            gaps.append(DataGap(
                field="symptoms.duration", label="Symptom duration",
                importance="recommended",
                message="Symptom duration was not reported."))
        if not data.medical_history:
            gaps.append(DataGap(
                field="medical_history", label="Previous conditions",
                importance="recommended",
                message="No previous conditions were entered. It is unknown whether the "
                        "patient has none or they were not reported."))
        if not data.medications:
            gaps.append(DataGap(
                field="medications", label="Current medications",
                importance="recommended",
                message="No current medications were entered. It is unknown whether the "
                        "patient takes none or they were not reported."))
        for i, med in enumerate(medications):
            if med.dose is None:
                gaps.append(DataGap(
                    field=f"medications[{i}]", label=f"Medication: {med.reported.value}",
                    importance="informational",
                    message="No dose was identified in this entry."))
        if not data.laboratory_results:
            gaps.append(DataGap(
                field="laboratory_results", label="Laboratory results",
                importance="informational",
                message="No laboratory results were provided."))
        return gaps

    @staticmethod
    def _summary_text(data) -> str:
        """Plain summary assembled only from reported values."""
        parts = []
        d = data.demographics
        demo = []
        if d.age is not None:
            demo.append(f"Age: {d.age} years")
        if d.sex is not None:
            demo.append(f"Sex: {d.sex}")
        if demo:
            parts.append(". ".join(demo) + ".")
        s = data.symptoms
        if s.description:
            sentence = f'Reported symptoms: "{s.description}"'
            if s.duration:
                sentence += f" (duration: {s.duration})"
            parts.append(sentence + ".")
        else:
            parts.append("No symptom description was provided.")
        if s.additional_context:
            parts.append(f'Additional information: "{s.additional_context}".')
        parts.append("Previous conditions reported: "
                     + (", ".join(data.medical_history) if data.medical_history else "none entered")
                     + ".")
        parts.append("Current medications reported: "
                     + (", ".join(data.medications) if data.medications else "none entered")
                     + ".")
        n = len(data.laboratory_results)
        parts.append(f"{n} laboratory result(s) submitted.")
        return " ".join(parts)


def summarize_patient(validated_data: Dict[str, Any],
                      llm: Optional[Any] = None) -> "PatientSummary":
    """Convenience function: run the Patient Data Agent once."""
    return PatientDataAgent(llm=llm).run(validated_data)
