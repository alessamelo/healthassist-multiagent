"""
Output schemas returned by agents and by the workflow.

Phase 1 only defines the validation response. Future agent outputs should
subclass `AgentOutput` and be added as optional fields on `WorkflowResponse`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, computed_field


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ValidationStatus(str, Enum):
    VALID = "valid"            # all checks passed
    INCOMPLETE = "incomplete"  # required information is missing
    INVALID = "invalid"        # wrong types / values / malformed measurements


class WorkflowStatus(str, Enum):
    VALIDATION_PASSED = "validation_passed"
    VALIDATION_FAILED = "validation_failed"
    ERROR = "error"


class FieldError(BaseModel):
    """A value that is present but has the wrong type or an invalid value."""

    field: str = Field(description="Dotted path, e.g. 'laboratory_results[0].value'.")
    label: str = Field(description="Human-readable field name for display.")
    message: str
    error_type: str = Field(description="Machine-readable error code.")
    input_value: Optional[str] = Field(
        default=None, description="Offending value, as text (truncated).")


class MissingInformation(BaseModel):
    """Information that was not provided."""

    field: str
    label: str
    message: str
    required: bool = Field(
        description="True: blocks validation (status 'incomplete'). "
                    "False: recommended only; does not block validation.")


class AgentOutput(BaseModel):
    """Common fields for every agent output (extension point)."""

    model_config = ConfigDict(use_enum_values=False)

    agent: str
    generated_at: datetime = Field(default_factory=_now)


class ValidationReport(AgentOutput):
    """Structured result of the Input Validator Agent."""

    agent: str = "input_validator"
    status: ValidationStatus
    message: str
    field_errors: List[FieldError] = Field(default_factory=list)
    missing_information: List[MissingInformation] = Field(default_factory=list)
    validated_data: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Normalized submission (JSON-serializable). Only set when status is 'valid'.")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_valid(self) -> bool:
        return self.status == ValidationStatus.VALID

    @property
    def required_missing(self) -> List[MissingInformation]:
        return [m for m in self.missing_information if m.required]

    @property
    def recommended_missing(self) -> List[MissingInformation]:
        return [m for m in self.missing_information if not m.required]


class WorkflowError(BaseModel):
    """Unexpected execution error (not a validation failure)."""

    node: str
    error_type: str
    message: str


class WorkflowResponse(BaseModel):
    """Final structured response returned by the LangGraph workflow."""

    status: WorkflowStatus
    message: str
    validation: Optional[ValidationReport] = None
    error: Optional[WorkflowError] = None
    completed_at: datetime = Field(default_factory=_now)
