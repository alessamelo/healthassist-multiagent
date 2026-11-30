import pytest

from conftest import MockLLM, load

agent_module = load("02_Agents.patient_data_agent")
ollama = load("05_Services.ollama_service")
schemas = load("04_Schemas")
validator = load("02_Agents.input_validator_agent")

PatientDataAgent = agent_module.PatientDataAgent
P = schemas.Provenance
M = schemas.ExtractionMethod

DESCRIPTION = "Severe headache in the mornings and mild nausea after meals, no fever."


def validated(payload):
    report = validator.InputValidatorAgent().run(payload)
    assert report.is_valid, report
    return report.validated_data


def run(payload, llm=None, use_llm=None):
    return PatientDataAgent(llm=llm, use_llm=use_llm).run(validated(payload))


@pytest.fixture
def rich_payload(payload):
    payload["symptoms"]["description"] = DESCRIPTION
    payload["medical_history"] = ["hypertension", "type 2 diabetes"]
    payload["medications"] = ["metformin 850 mg twice daily", "losartan 50mg", "aspirin"]
    return payload


GOOD_LLM_RESPONSE = {"symptoms": [
    {"name": "headache", "body_site": None, "severity": "severe", "timing": "in the mornings",
     "negated": False, "source_text": "Severe headache in the mornings"},
    {"name": "nausea", "body_site": None, "severity": "mild", "timing": "after meals",
     "negated": False, "source_text": "mild nausea after meals"},
    {"name": "fever", "body_site": None, "severity": None, "timing": None,
     "negated": True, "source_text": "no fever"},
]}


# ---------------- Valid input ----------------
def test_valid_input_produces_structured_summary(rich_payload):
    llm = MockLLM(GOOD_LLM_RESPONSE)
    summary = run(rich_payload, llm=llm, use_llm=True)

    assert isinstance(summary, schemas.PatientSummary)
    assert summary.agent == "patient_data_agent"
    assert summary.demographics.age.value == 45
    assert summary.demographics.sex.value == "Female"
    assert summary.laboratory_results_received == 2
    assert [h.condition.value for h in summary.medical_history] == \
        ["hypertension", "type 2 diabetes"]
    assert summary.llm_used is True and summary.llm_model == "mock-model"
    assert len(llm.calls) == 1 and DESCRIPTION in llm.calls[0]["user"]


def test_original_information_is_preserved_verbatim(rich_payload):
    summary = run(rich_payload, use_llm=False)
    reported = summary.symptoms.reported_description
    assert reported.value == DESCRIPTION
    assert reported.provenance == P.REPORTED and reported.method == M.VERBATIM
    assert summary.symptoms.duration.value == "3 days"
    assert [m.reported.value for m in summary.medications] == rich_payload["medications"]
    for item in summary.medical_history:
        assert item.condition.provenance == P.REPORTED


def test_inferred_values_are_labelled_and_rule_based(payload):
    for age, group in [(10, "pediatric"), (45, "adult"), (64, "adult"), (65, "older adult")]:
        payload["demographics"]["age"] = age
        ag = run(payload, use_llm=False).demographics.age_group
        assert ag.value == group
        assert ag.provenance == P.INFERRED and ag.method == M.RULE and ag.rule


def test_medication_rule_extraction(rich_payload):
    meds = run(rich_payload, use_llm=False).medications
    metformin, losartan, aspirin = meds
    assert metformin.name.value == "metformin"
    assert metformin.dose.value == 850.0 and metformin.dose_unit.value == "mg"
    assert metformin.frequency.value == "twice daily"
    assert metformin.dose.provenance == P.EXTRACTED and metformin.dose.method == M.RULE
    assert losartan.dose.value == 50.0 and losartan.frequency is None
    # Nothing is guessed when the entry contains no dose or frequency.
    assert aspirin.name is None and aspirin.dose is None and aspirin.frequency is None


def test_summary_text_uses_only_reported_values(rich_payload):
    text = run(rich_payload, use_llm=False).summary_text
    assert "Age: 45 years" in text and "Sex: Female" in text
    assert DESCRIPTION in text and "hypertension" in text
    assert "adult" not in text.lower()  # inferred age group is not in the summary text


# ---------------- LLM extraction safeguards ----------------
def test_llm_items_are_verified_against_the_text(rich_payload):
    response = {"symptoms": GOOD_LLM_RESPONSE["symptoms"] + [
        {"name": "chest pain", "negated": False, "source_text": "chest pain"},   # not in text
        {"name": "dizziness", "negated": False, "source_text": ""},               # no evidence
        "not an object",
    ]}
    sym = run(rich_payload, llm=MockLLM(response), use_llm=True).symptoms
    names = [s.name for s in sym.extracted_symptoms]
    assert names == ["headache", "nausea", "fever"]
    assert "3 unverifiable item(s) were discarded" in sym.extraction_note
    fever = sym.extracted_symptoms[2]
    assert fever.negated is True
    assert all(s.provenance == P.EXTRACTED and s.method == M.LLM for s in sym.extracted_symptoms)


def test_llm_attributes_not_in_text_are_removed(rich_payload):
    response = {"symptoms": [{"name": "headache", "body_site": "head", "severity": "severe",
                              "timing": "for two weeks", "negated": False,
                              "source_text": "Severe headache"}]}
    summary = run(rich_payload, llm=MockLLM(response), use_llm=True)
    item = summary.symptoms.extracted_symptoms[0]
    assert item.severity == "severe"
    assert item.body_site is None   # 'head' only appears inside 'headache'
    assert item.timing is None      # not stated in the text
    assert any("body_site" in n for n in summary.processing_notes)


def test_duplicate_llm_items_are_merged(rich_payload):
    dup = GOOD_LLM_RESPONSE["symptoms"][0]
    sym = run(rich_payload, llm=MockLLM({"symptoms": [dup, dict(dup)]}), use_llm=True).symptoms
    assert len(sym.extracted_symptoms) == 1


@pytest.mark.parametrize("bad", [{"items": []}, {"symptoms": "headache"}, {}])
def test_malformed_llm_output_yields_no_symptoms(rich_payload, bad):
    sym = run(rich_payload, llm=MockLLM(bad), use_llm=True).symptoms
    assert sym.extracted_symptoms == []


def test_ollama_unavailable_degrades_gracefully(rich_payload):
    llm = MockLLM(error=ollama.OllamaUnavailableError("connection refused"))
    summary = run(rich_payload, llm=llm, use_llm=True)
    assert summary.symptoms.extraction_status == "unavailable"
    assert summary.symptoms.extracted_symptoms == []
    assert summary.symptoms.reported_description.value == DESCRIPTION
    assert summary.llm_used is False
    assert any("connection refused" in n for n in summary.processing_notes)


def test_ollama_bad_output_is_reported_as_failed(rich_payload):
    llm = MockLLM(error=ollama.OllamaError("not valid JSON"))
    summary = run(rich_payload, llm=llm, use_llm=True)
    assert summary.symptoms.extraction_status == "failed"
    assert summary.symptoms.extracted_symptoms == []


def test_llm_disabled_by_configuration(rich_payload):
    llm = MockLLM(GOOD_LLM_RESPONSE)
    summary = run(rich_payload, llm=llm)  # conftest sets HEALTHASSIST_USE_LLM=0
    assert summary.symptoms.extraction_status == "disabled"
    assert llm.calls == []


# ---------------- Missing symptoms / incomplete histories ----------------
def test_missing_symptoms_does_not_call_llm(payload):
    payload["symptoms"] = {"description": None, "duration": None, "additional_context": None}
    llm = MockLLM(GOOD_LLM_RESPONSE)
    summary = run(payload, llm=llm, use_llm=True)
    assert llm.calls == []
    assert summary.symptoms.extraction_status == "not_needed"
    assert summary.symptoms.reported_description is None
    assert "symptoms.description" in {g.field for g in summary.data_gaps}
    assert "No symptom description was provided." in summary.summary_text


def test_incomplete_history_is_reported_as_data_gaps(payload):
    payload["symptoms"]["duration"] = None
    payload["medical_history"] = []
    payload["medications"] = []
    payload["laboratory_results"] = []
    summary = run(payload, use_llm=False)
    gaps = {g.field: g for g in summary.data_gaps}
    assert {"symptoms.duration", "medical_history", "medications",
            "laboratory_results"} <= set(gaps)
    assert "unknown whether" in gaps["medical_history"].message
    # Missing information is never filled in.
    assert summary.medical_history == [] and summary.medications == []
    assert "none entered" in summary.summary_text


def test_medication_without_dose_is_informational_gap(rich_payload):
    gaps = run(rich_payload, use_llm=False).data_gaps
    aspirin_gap = [g for g in gaps if g.field == "medications[2]"]
    assert aspirin_gap and aspirin_gap[0].importance == "informational"


# ---------------- Errors ----------------
@pytest.mark.parametrize("bad", [None, "text", {"demographics": {"age": "x"}}])
def test_invalid_input_raises(bad):
    with pytest.raises(Exception):
        PatientDataAgent(use_llm=False).run(bad)


def test_unparsable_output_is_retried_once_then_failed(rich_payload):
    llm = MockLLM("this is not JSON")
    summary = run(rich_payload, llm=llm, use_llm=True)
    assert len(llm.calls) == 2  # LCEL .with_retry on OutputParserException
    assert summary.symptoms.extraction_status == "failed"


def test_prompt_sent_to_model_contains_few_shot_examples(rich_payload):
    llm = MockLLM(GOOD_LLM_RESPONSE)
    run(rich_payload, llm=llm, use_llm=True)
    call = llm.calls[0]
    assert call["n_messages"] == 10  # system + 4 example pairs + patient text
    assert "Output format" in call["system"] and "source_text" in call["system"]


def test_unexpected_llm_exception_propagates(rich_payload):
    llm = MockLLM(error=ZeroDivisionError("bug"))
    with pytest.raises(ZeroDivisionError):
        run(rich_payload, llm=llm, use_llm=True)


def test_output_is_json_serializable(rich_payload):
    data = run(rich_payload, llm=MockLLM(GOOD_LLM_RESPONSE), use_llm=True).model_dump(mode="json")
    assert data["symptoms"]["extracted_symptoms"][0]["provenance"] == "extracted"
    assert data["demographics"]["age_group"]["provenance"] == "inferred"
