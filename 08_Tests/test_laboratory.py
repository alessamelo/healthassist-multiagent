"""Laboratory tools (R8), safety screener and the parallel laboratory agent (R4)."""

import pytest

from conftest import load

lab = load("05_Services.laboratory_service")
screen_symptoms = load("02_Agents.safety_screener").screen_symptoms
LaboratoryAgent = load("02_Agents.laboratory_agent").LaboratoryAgent
schemas = load("04_Schemas")


# ---------------- Tools ----------------
def test_find_test_uses_aliases():
    assert lab.find_test("Serum Creatinine") == "creatinine"
    assert lab.find_test("SGPT") == "alt"
    assert lab.find_test("Glucose") is None


def test_convert_units():
    out = lab.convert_units.invoke({"test": "creatinine", "value": 176.8, "unit": "µmol/L"})
    assert out["converted"] and out["unit"] == "mg/dL" and out["value"] == pytest.approx(2.0, 0.01)
    assert not lab.convert_units.invoke({"test": "albumin", "value": 4, "unit": "mmol"})["converted"]


@pytest.mark.parametrize("test,value,flag,severity", [
    ("Creatinine", 1.0, "normal", "none"),
    ("Creatinine", 2.1, "high", "mild"),
    ("ALT", 210, "high", "marked"),         # more than 3x the upper limit
    ("Potassium", 6.5, "high", "critical"),
    ("Albumin", 2.0, "low", "mild"),
])
def test_check_reference_range(test, value, flag, severity):
    out = lab.check_reference_range.invoke({"test": test, "value": value,
                                            "unit": lab.load_rules()["tests"][lab.find_test(test)]["unit"]})
    assert (out["flag"], out["severity"]) == (flag, severity)


def test_reported_range_has_priority():
    out = lab.check_reference_range.invoke({"test": "Creatinine", "value": 1.25,
                                            "unit": "mg/dL", "lower": 0.5, "upper": 1.1})
    assert out["flag"] == "high" and "(reported)" in out["reference_range"]


def test_out_of_scope_and_unknown_unit():
    assert lab.check_reference_range.invoke(
        {"test": "Glucose", "value": 99, "unit": "mg/dL"})["system"] is None
    assert lab.check_reference_range.invoke(
        {"test": "Albumin", "value": 4, "unit": "mmol"})["flag"] == "unknown"


def test_calculate_egfr_ckd_epi_2021():
    assert lab.calculate_egfr.invoke({"creatinine_mg_dl": 2.1, "age": 58, "sex": "Male"}) \
        == pytest.approx(35.8, abs=0.2)
    assert lab.calculate_egfr.invoke({"creatinine_mg_dl": 1.0, "age": 30, "sex": "Other"}) is None


# ---------------- Safety screener ----------------
def test_red_flags_respect_negation():
    assert screen_symptoms("I felt confused this morning") != []
    assert screen_symptoms("No chest pain and no confusion") == []
    assert screen_symptoms("") == []


# ---------------- Laboratory agent ----------------
def test_laboratory_agent_combines_parallel_branches():
    analysis, safety = LaboratoryAgent().run({
        "demographics": {"age": 58, "sex": "Male"},
        "symptoms": {"description": "Tired."},
        "laboratory_results": [
            {"test": "Creatinine", "value": 2.1, "unit": "mg/dL"},
            {"test": "ALT", "value": 210, "unit": "U/L"},
            {"test": "Glucose", "value": 99, "unit": "mg/dL"}]})
    systems = {f.test: f.system for f in analysis.findings}
    assert systems["Creatinine"] == "renal" and systems["ALT"] == "hepatic"
    assert any(f.test.startswith("eGFR (calculated") for f in analysis.findings)
    assert analysis.out_of_scope_tests == ["Glucose"]
    assert safety.urgency_level == schemas.Urgency.PROMPT   # ALT is "marked"


def test_critical_value_is_a_red_flag():
    _, safety = LaboratoryAgent().run({
        "demographics": {"age": 40, "sex": "Female"}, "symptoms": {},
        "laboratory_results": [{"test": "Potassium", "value": 6.8, "unit": "mmol/L"}]})
    assert safety.urgency_level == schemas.Urgency.EMERGENCY
    assert "Critical value" in safety.red_flags[0]
