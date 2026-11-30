"""
Input Validator Agent.

Validates the patient + laboratory payload submitted by the frontend against
the Pydantic schemas in 04_Schemas and returns a structured ValidationReport.

Scope: DATA VALIDATION ONLY. This agent does not interpret laboratory values,
compare them with reference intervals, retrieve evidence, screen for safety
concerns, or produce any clinical content.

Outcomes
--------
valid       Structure, types and values are correct and all required
            information is present. The normalized data is returned.
incomplete  Values are well-formed, but required information is missing.
invalid     At least one value has a wrong type, an invalid value, or a
            laboratory measurement is malformed.

Recommended (non-blocking) information, such as a reference interval for each
laboratory result, is reported in `missing_information` with required=False.
"""

from __future__ import annotations

import importlib
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from pydantic import ValidationError

_schemas = importlib.import_module("04_Schemas")
PatientSubmission = _schemas.PatientSubmission
ValidationReport = _schemas.ValidationReport
ValidationStatus = _schemas.ValidationStatus
FieldError = _schemas.FieldError
MissingInformation = _schemas.MissingInformation
SEX_VALUES = _schemas.SEX_VALUES

# ---------------------------------------------------------------------------
# COMPLETENESS RULES
# ---------------------------------------------------------------------------
# Fields required for an assessment. Age and sex are required because
# laboratory reference intervals commonly depend on them.
REQUIRED_FIELDS: List[Tuple[str, str]] = [
    ("demographics.age", "Age"),
    ("demographics.sex", "Sex"),
]

# At least one of these must be provided (same rule as the frontend review step).
AT_LEAST_ONE_OF: List[Tuple[str, str]] = [
    ("symptoms.description", "Symptom description"),
    ("laboratory_results", "Laboratory results"),
]

# ---------------------------------------------------------------------------
# DISPLAY LABELS
# ---------------------------------------------------------------------------
FIELD_LABELS = {
    "demographics": "Demographics",
    "demographics.age": "Age",
    "demographics.sex": "Sex",
    "symptoms": "Symptoms",
    "symptoms.description": "Symptom description",
    "symptoms.duration": "Symptom duration",
    "symptoms.additional_context": "Additional information",
    "medical_history": "Previous conditions",
    "medications": "Current medications",
    "laboratory_results": "Laboratory results",
}
LAB_FIELD_LABELS = {
    "test": "Test",
    "value": "Value",
    "unit": "Unit",
    "date": "Date",
    "reference_interval": "Reference interval",
    "reference_interval.lower": "Reference interval (lower bound)",
    "reference_interval.upper": "Reference interval (upper bound)",
}

FRIENDLY_MESSAGES = {
    "int_type": "Must be a whole number.",
    "int_from_float": "Must be a whole number.",
    "float_type": "Must be a number.",
    "string_type": "Must be text.",
    "list_type": "Must be a list.",
    "model_type": "Has an invalid structure.",
    "dict_type": "Has an invalid structure.",
    "date_parsing": "Must be a valid date in YYYY-MM-DD format.",
    "date_from_datetime_parsing": "Must be a valid date in YYYY-MM-DD format.",
    "date_type": "Must be a valid date in YYYY-MM-DD format.",
    "extra_forbidden": "Unexpected field. It is not part of the submission format.",
    "literal_error": f"Must be one of: {', '.join(SEX_VALUES)}.",
}

Loc = Sequence[Union[str, int]]


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------
def _path(loc: Loc) -> str:
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out or "(root)"


def _lab_name(data: Any, index: int) -> Optional[str]:
    try:
        name = data["laboratory_results"][index].get("test")
    except (KeyError, IndexError, TypeError, AttributeError):
        return None
    return name.strip() if isinstance(name, str) and name.strip() else None


def _label(loc: Loc, data: Any) -> str:
    if len(loc) >= 2 and loc[0] == "laboratory_results" and isinstance(loc[1], int):
        index = loc[1]
        name = _lab_name(data, index)
        prefix = f"Laboratory result {index + 1}" + (f" ({name})" if name else "")
        sub = ".".join(str(p) for p in loc[2:])
        return f"{prefix}: {LAB_FIELD_LABELS.get(sub, sub)}" if sub else prefix
    if len(loc) >= 2 and loc[0] in ("medical_history", "medications") and isinstance(loc[1], int):
        return f"{FIELD_LABELS[loc[0]]}, entry {loc[1] + 1}"
    key = ".".join(str(p) for p in loc)
    return FIELD_LABELS.get(key, key or "Submission")


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _short(value: Any, limit: int = 80) -> Optional[str]:
    if value is None:
        return None
    text = repr(value) if not isinstance(value, str) else value
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _message(error: Dict[str, Any]) -> str:
    etype = error.get("type", "")
    if etype in FRIENDLY_MESSAGES:
        return FRIENDLY_MESSAGES[etype]
    msg = str(error.get("msg", "Invalid value."))
    if msg.startswith("Value error, "):
        msg = msg[len("Value error, "):]
    msg = msg[:1].upper() + msg[1:]
    return msg if msg.endswith(".") else msg + "."


def _get(data: Any, dotted: str) -> Any:
    current = data
    for part in dotted.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


# ---------------------------------------------------------------------------
# AGENT
# ---------------------------------------------------------------------------
class InputValidatorAgent:
    """Validates frontend submissions. Performs no clinical reasoning."""

    name = "input_validator"

    def run(self, patient_data: Any) -> "ValidationReport":
        if not isinstance(patient_data, dict):
            return ValidationReport(
                status=ValidationStatus.INVALID,
                message="The submission must be a JSON object with patient and "
                        "laboratory information.",
                field_errors=[FieldError(
                    field="(root)", label="Submission",
                    message=f"Expected an object, received {type(patient_data).__name__}.",
                    error_type="model_type", input_value=_short(patient_data))],
            )

        field_errors: List[FieldError] = []
        missing: List[MissingInformation] = []
        model = None

        # 1. Structural / type / value validation with the Pydantic schemas.
        try:
            model = PatientSubmission.model_validate(patient_data)
        except ValidationError as exc:
            for err in exc.errors():
                loc = err.get("loc", ())
                path = _path(loc)
                label = _label(loc, patient_data)
                value = err.get("input")
                is_missing = err.get("type") == "missing" or (
                    _is_blank(value) and err.get("type") in (
                        "string_too_short", "string_type", "float_type", "int_type"))
                if is_missing:
                    missing.append(MissingInformation(
                        field=path, label=label, required=True,
                        message=f"{label} is required."))
                else:
                    field_errors.append(FieldError(
                        field=path, label=label, message=_message(err),
                        error_type=str(err.get("type")), input_value=_short(value)))

        reported = {e.field for e in field_errors} | {m.field for m in missing}

        # 2. Completeness rules (checked on the raw submission).
        for path, label in REQUIRED_FIELDS:
            if path not in reported and _is_blank(_get(patient_data, path)):
                missing.append(MissingInformation(
                    field=path, label=label, required=True,
                    message=f"{label} is required."))

        def _provided(path: str) -> bool:
            value = _get(patient_data, path)
            return bool(value) and not _is_blank(value)

        if not any(_provided(path) for path, _ in AT_LEAST_ONE_OF):
            labels = " or ".join(label.lower() for _, label in AT_LEAST_ONE_OF)
            missing.append(MissingInformation(
                field="|".join(path for path, _ in AT_LEAST_ONE_OF),
                label="Symptom description or laboratory results",
                required=True,
                message=f"Provide at least a {labels}."))

        # 3. Recommended (non-blocking) information for each laboratory result.
        labs = patient_data.get("laboratory_results")
        if isinstance(labs, list):
            for index, lab in enumerate(labs):
                if isinstance(lab, dict) and lab.get("reference_interval") is None:
                    path = f"laboratory_results[{index}].reference_interval"
                    label = _label(("laboratory_results", index, "reference_interval"),
                                   patient_data)
                    missing.append(MissingInformation(
                        field=path, label=label, required=False,
                        message="No reference interval was provided. It is recommended "
                                "for interpreting this result in later stages."))

        # 4. Outcome.
        required_missing = [m for m in missing if m.required]
        recommended_missing = [m for m in missing if not m.required]

        if field_errors:
            status = ValidationStatus.INVALID
            message = (f"{len(field_errors)} field(s) contain invalid values. "
                       "Correct them and submit again.")
            if required_missing:
                message += f" {len(required_missing)} required item(s) are also missing."
        elif required_missing:
            status = ValidationStatus.INCOMPLETE
            message = ("Required information is missing: "
                       + ", ".join(m.label for m in required_missing) + ".")
        else:
            status = ValidationStatus.VALID
            message = "The submitted information passed validation."
            if recommended_missing:
                message += (f" {len(recommended_missing)} recommended item(s) were not "
                            "provided.")

        return ValidationReport(
            status=status,
            message=message,
            field_errors=field_errors,
            missing_information=missing,
            validated_data=model.model_dump(mode="json")
            if status == ValidationStatus.VALID and model is not None else None,
        )


def validate_input(patient_data: Any) -> "ValidationReport":
    """Convenience function: run the Input Validator Agent once."""
    return InputValidatorAgent().run(patient_data)
