import datetime as dt

import pytest
from pydantic import ValidationError

from conftest import load

schemas = load("04_Schemas")


def _types(exc: ValidationError):
    return {(tuple(e["loc"]), e["type"]) for e in exc.errors()}


# ---------------- Patient ----------------
def test_valid_patient_submission(payload):
    model = schemas.PatientSubmission.model_validate(payload)
    assert model.demographics.age == 45
    assert model.demographics.sex == "Female"
    assert len(model.laboratory_results) == 2


def test_optional_fields_accept_none_like_the_frontend(payload):
    payload["demographics"] = {"age": None, "sex": None}
    payload["symptoms"] = {"description": None, "duration": None, "additional_context": None}
    model = schemas.PatientSubmission.model_validate(payload)
    assert model.demographics.age is None and model.symptoms.description is None


def test_blank_strings_are_normalized_to_none(payload):
    payload["symptoms"]["duration"] = "   "
    assert schemas.PatientSubmission.model_validate(payload).symptoms.duration is None


def test_missing_required_sections(payload):
    del payload["demographics"]
    del payload["symptoms"]
    with pytest.raises(ValidationError) as exc:
        schemas.PatientSubmission.model_validate(payload)
    assert {(("demographics",), "missing"), (("symptoms",), "missing")} <= _types(exc.value)


@pytest.mark.parametrize("age,etype", [
    ("forty", "int_type"), ("45", "int_type"), (45.5, "int_type"),
    (True, "int_type"), (-1, "greater_than_equal"), (150, "less_than_equal"),
])
def test_invalid_age(payload, age, etype):
    payload["demographics"]["age"] = age
    with pytest.raises(ValidationError) as exc:
        schemas.PatientSubmission.model_validate(payload)
    assert (("demographics", "age"), etype) in _types(exc.value)


def test_invalid_sex_value(payload):
    payload["demographics"]["sex"] = "Unknown"
    with pytest.raises(ValidationError) as exc:
        schemas.PatientSubmission.model_validate(payload)
    assert (("demographics", "sex"), "literal_error") in _types(exc.value)


def test_invalid_list_type(payload):
    payload["medications"] = "not a list"
    with pytest.raises(ValidationError) as exc:
        schemas.PatientSubmission.model_validate(payload)
    assert (("medications",), "list_type") in _types(exc.value)


def test_unknown_fields_are_rejected(payload):
    payload["diagnosis"] = "should not be accepted"
    with pytest.raises(ValidationError) as exc:
        schemas.PatientSubmission.model_validate(payload)
    assert (("diagnosis",), "extra_forbidden") in _types(exc.value)


# ---------------- Laboratory ----------------
def test_valid_laboratory_result_with_different_units(payload):
    labs = schemas.PatientSubmission.model_validate(payload).laboratory_results
    assert [lab.unit for lab in labs] == ["mg/dL", "U/L"]
    assert labs[0].date == dt.date(2026, 1, 15)
    assert labs[0].reference_interval.lower == 0.5
    assert labs[1].reference_interval.lower is None


def test_reference_interval_is_optional():
    lab = schemas.LaboratoryResult(test="Analyte", value=2, unit="g/L")
    assert lab.reference_interval is None and lab.date is None


def test_missing_unit():
    with pytest.raises(ValidationError) as exc:
        schemas.LaboratoryResult.model_validate({"test": "Analyte", "value": 1.0})
    assert (("unit",), "missing") in _types(exc.value)


def test_empty_unit_and_test_name():
    with pytest.raises(ValidationError) as exc:
        schemas.LaboratoryResult.model_validate({"test": "  ", "value": 1.0, "unit": ""})
    found = _types(exc.value)
    assert (("test",), "string_too_short") in found
    assert (("unit",), "string_too_short") in found


@pytest.mark.parametrize("value", ["abc", "1.2", None, True, float("nan"), float("inf")])
def test_invalid_laboratory_values(value):
    with pytest.raises(ValidationError):
        schemas.LaboratoryResult.model_validate({"test": "Analyte", "value": value, "unit": "U/L"})


def test_negative_values_are_allowed():
    assert schemas.LaboratoryResult(test="Analyte", value=-2.5, unit="mmol/L").value == -2.5


@pytest.mark.parametrize("interval", [{}, {"lower": None, "upper": None},
                                      {"lower": 5, "upper": 1}, {"lower": "low"},
                                      {"lower": 1, "upper": 2, "text": "x"}])
def test_invalid_reference_intervals(interval):
    with pytest.raises(ValidationError):
        schemas.LaboratoryResult.model_validate(
            {"test": "Analyte", "value": 1, "unit": "U/L", "reference_interval": interval})


@pytest.mark.parametrize("date", ["20/11/2026", "not a date", "2999-01-01"])
def test_invalid_dates(date):
    with pytest.raises(ValidationError):
        schemas.LaboratoryResult.model_validate(
            {"test": "Analyte", "value": 1, "unit": "U/L", "date": date})


# ---------------- Report ----------------
def test_validation_report_serialization_roundtrip():
    report = schemas.ValidationReport(
        status=schemas.ValidationStatus.INCOMPLETE,
        message="Missing data.",
        missing_information=[schemas.MissingInformation(
            field="demographics.age", label="Age", message="Age is required.", required=True)],
    )
    data = report.model_dump(mode="json")
    assert data["status"] == "incomplete" and data["is_valid"] is False
    assert data["agent"] == "input_validator"
    restored = schemas.ValidationReport.model_validate(
        {k: v for k, v in data.items() if k != "is_valid"})
    assert restored.required_missing[0].field == "demographics.age"
    assert isinstance(report.model_dump_json(), str)


def test_workflow_response_serialization():
    response = schemas.WorkflowResponse(
        status=schemas.WorkflowStatus.ERROR, message="Failure",
        error=schemas.WorkflowError(node="input_validator", error_type="RuntimeError",
                                    message="boom"))
    data = response.model_dump(mode="json")
    assert data["status"] == "error" and data["error"]["node"] == "input_validator"
    assert data["validation"] is None
