"""
Patient information schemas.

Mirrors the payload built by
01_Frontend/components/patient_form.py::build_patient_payload:

    {
        "demographics": {"age": int | None, "sex": "Female" | "Male" | "Other" | None},
        "symptoms": {"description": str | None, "duration": str | None,
                     "additional_context": str | None},
        "medical_history": [str, ...],
        "medications": [str, ...],
        "laboratory_results": [LaboratoryResult, ...]
    }

These schemas enforce STRUCTURE and TYPES. Most fields are optional at this
level because the form allows leaving them empty (None). Which fields are
required for an assessment is decided by the Input Validator Agent
(02_Agents/input_validator_agent.py, REQUIRED_FIELDS).
"""

from __future__ import annotations

from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .laboratory_schema import LaboratoryResult

SEX_VALUES = ("Female", "Male", "Other")
Sex = Literal["Female", "Male", "Other"]

TEXT_SHORT_MAX = 200
TEXT_LONG_MAX = 4000
LIST_ITEM_MAX = 200
LIST_MAX_ITEMS = 50

ListItem = Annotated[str, Field(min_length=1, max_length=LIST_ITEM_MAX)]


def _blank_to_none(value):
    if isinstance(value, str) and not value.strip():
        return None
    return value


class Demographics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age: Optional[int] = Field(
        default=None, ge=0, le=120, strict=True,
        description="Age in years. The form sends None when age is not provided.")
    sex: Optional[Sex] = Field(
        default=None,
        description="Sex as selected in the form. None means 'Not specified'.")


class Symptoms(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    description: Optional[str] = Field(default=None, max_length=TEXT_LONG_MAX)
    duration: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    additional_context: Optional[str] = Field(default=None, max_length=TEXT_LONG_MAX)

    _blank = field_validator("description", "duration", "additional_context",
                             mode="before")(_blank_to_none)


class PatientInformation(BaseModel):
    """Patient data collected by the patient form (without laboratory results)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    demographics: Demographics
    symptoms: Symptoms
    medical_history: List[ListItem] = Field(default_factory=list, max_length=LIST_MAX_ITEMS)
    medications: List[ListItem] = Field(default_factory=list, max_length=LIST_MAX_ITEMS)


class PatientSubmission(PatientInformation):
    """Complete payload submitted by the frontend (patient + laboratory forms)."""

    laboratory_results: List[LaboratoryResult] = Field(default_factory=list,
                                                       max_length=100)
