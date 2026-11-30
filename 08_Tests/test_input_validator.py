import sys

import pytest

from conftest import ROOT, load

agent_module = load("02_Agents.input_validator_agent")
schemas = load("04_Schemas")
Status = schemas.ValidationStatus


def run(data):
    return agent_module.InputValidatorAgent().run(data)


def fields(items):
    return {item.field for item in items}


def test_valid_input_preserves_original_information(payload):
    report = run(payload)
    assert report.status == Status.VALID and report.is_valid
    assert report.field_errors == []
    assert [m for m in report.missing_information if m.required] == []
    data = report.validated_data
    assert data["demographics"] == payload["demographics"]
    assert data["symptoms"] == payload["symptoms"]
    assert data["medical_history"] == payload["medical_history"]
    assert data["laboratory_results"][0]["reference_interval"] == {"lower": 0.5, "upper": 1.3}
    assert data["laboratory_results"][1]["value"] == 30.0
    # Validation only: no clinical fields are added to the data.
    assert set(data) == set(payload)


def test_missing_age_and_sex_is_incomplete(payload):
    payload["demographics"] = {"age": None, "sex": None}
    report = run(payload)
    assert report.status == Status.INCOMPLETE
    assert {"demographics.age", "demographics.sex"} <= fields(report.required_missing)
    assert report.validated_data is None


def test_missing_demographics_section_is_incomplete(payload):
    del payload["demographics"]
    report = run(payload)
    assert report.status == Status.INCOMPLETE
    assert "demographics" in fields(report.required_missing)


def test_no_symptoms_and_no_labs_is_incomplete(payload):
    payload["symptoms"]["description"] = None
    payload["laboratory_results"] = []
    report = run(payload)
    assert report.status == Status.INCOMPLETE
    assert any("laboratory_results" in m.field for m in report.required_missing)


def test_symptoms_only_is_valid(payload):
    payload["laboratory_results"] = []
    assert run(payload).status == Status.VALID


def test_invalid_field_types_are_invalid(payload):
    payload["demographics"]["age"] = "forty-five"
    payload["medications"] = "aspirin"
    report = run(payload)
    assert report.status == Status.INVALID
    assert {"demographics.age", "medications"} <= fields(report.field_errors)
    age_error = next(e for e in report.field_errors if e.field == "demographics.age")
    assert age_error.label == "Age" and age_error.input_value == "forty-five"


def test_missing_unit_is_reported_as_missing(payload):
    payload["laboratory_results"][0]["unit"] = ""
    report = run(payload)
    assert report.status == Status.INCOMPLETE
    missing = next(m for m in report.required_missing
                   if m.field == "laboratory_results[0].unit")
    assert "Test analyte 1" in missing.label


def test_missing_reference_interval_is_recommended_not_blocking(payload):
    payload["laboratory_results"][0]["reference_interval"] = None
    report = run(payload)
    assert report.status == Status.VALID
    rec = [m for m in report.missing_information if not m.required]
    assert fields(rec) == {"laboratory_results[0].reference_interval"}
    assert "recommended" in report.message


@pytest.mark.parametrize("value", ["abc", None, float("nan")])
def test_invalid_laboratory_values_are_invalid_or_missing(payload, value):
    payload["laboratory_results"][1]["value"] = value
    report = run(payload)
    assert report.status in (Status.INVALID, Status.INCOMPLETE)
    assert "laboratory_results[1].value" in fields(report.field_errors) | fields(
        report.missing_information)
    if value == "abc" or value != value:  # string or NaN -> malformed
        assert report.status == Status.INVALID


def test_malformed_reference_interval_is_invalid(payload):
    payload["laboratory_results"][0]["reference_interval"] = {"lower": 10, "upper": 1}
    report = run(payload)
    assert report.status == Status.INVALID
    assert "laboratory_results[0].reference_interval" in fields(report.field_errors)


def test_invalid_takes_priority_over_incomplete(payload):
    payload["demographics"] = {"age": None, "sex": None}
    payload["laboratory_results"][0]["value"] = "high"
    report = run(payload)
    assert report.status == Status.INVALID
    assert report.required_missing  # missing data is still reported


@pytest.mark.parametrize("data", [None, "text", 42, ["list"]])
def test_non_object_input_is_invalid(data):
    report = run(data)
    assert report.status == Status.INVALID
    assert report.field_errors[0].field == "(root)"


def test_report_is_json_serializable(payload):
    payload["demographics"]["sex"] = "Unknown"
    data = run(payload).model_dump(mode="json")
    assert data["status"] == "invalid"
    assert data["field_errors"][0]["error_type"] == "literal_error"


def test_frontend_payload_builder_is_compatible_with_validator():
    """The payload produced by the real frontend helpers passes validation."""
    sys.path.insert(0, str(ROOT / "01_Frontend"))
    from components.laboratory_form import parse_laboratory_rows
    from components.patient_form import build_patient_payload

    rows = [
        {"Test": "Test analyte", "Value": "2.0", "Unit": "mg/dL",
         "Ref. low": "0.5", "Ref. high": "1.2", "Date": "2026-01-10"},
        {"Test": "", "Value": "", "Unit": "", "Ref. low": "", "Ref. high": "", "Date": ""},
        {"Test": "Other analyte", "Value": "15", "Unit": "U/L",
         "Ref. low": None, "Ref. high": None, "Date": None},
    ]
    labs, errors = parse_laboratory_rows(rows)
    assert errors == []
    values = {"age": 50, "sex": "Male", "symptoms": "Synthetic", "duration": "",
              "additional_context": "", "medical_history": "a, b", "medications": ""}
    report = run(build_patient_payload(values, labs))
    assert report.status == Status.VALID
    assert report.validated_data["laboratory_results"][1]["reference_interval"] is None
