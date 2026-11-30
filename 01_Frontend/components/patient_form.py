"""
Stage A.1 - Patient information form.

The payload produced by `build_patient_payload` keeps exactly the structure of
the original single-page form so the agents receive the same data contract:

{
    "demographics": {"age": int | None, "sex": str | None},
    "symptoms": {"description": str | None, "duration": str | None,
                 "additional_context": str | None},
    "medical_history": [str, ...],
    "medications": [str, ...],
    "laboratory_results": [{"test": str, "value": float, "unit": str,
                            "date": str | None,
                            "reference_interval": {...} | None}, ...]
}
The matching Pydantic schema is 04_Schemas/patient_schema.py::PatientSubmission.
Age and sex are required by the Input Validator Agent.
"""

import streamlit as st

from components.ui import html, icon

SEX_OPTIONS = ["Not specified", "Female", "Male", "Other"]

PATIENT_DEFAULTS = {
    "age": 0,
    "sex": "Not specified",
    "symptoms": "",
    "duration": "",
    "additional_context": "",
    "medical_history": "",
    "medications": "",
}

STATE_KEY = "ha_patient"


def get_patient_values() -> dict:
    if STATE_KEY not in st.session_state:
        st.session_state[STATE_KEY] = dict(PATIENT_DEFAULTS)
    return st.session_state[STATE_KEY]


def reset_patient_values() -> None:
    st.session_state[STATE_KEY] = dict(PATIENT_DEFAULTS)


def _group(icon_name: str, title: str, description: str) -> None:
    html(f"""
        <div class="ha-form-group-head">
            {icon(icon_name, "ha-form-group-icon")}
            <div>
                <div class="ha-form-group-title">{title}</div>
                <div class="ha-form-group-desc">{description}</div>
            </div>
        </div>
    """)


def render_patient_form() -> bool:
    """Render the patient form. Returns True when the user continues."""
    values = get_patient_values()

    with st.form("patient_information_form", border=False):
        with st.container(key="ha_card_demographics"):
            _group("patient", "Demographics",
                   'Basic patient characteristics used to contextualize results. '
                   'Fields marked <span class="ha-required">*</span> are required.')
            c1, c2 = st.columns(2)
            with c1:
                age = st.number_input(
                    "Age (years) *", min_value=0, max_value=120,
                    value=int(values["age"]),
                    help="Required. A value of 0 is treated as not provided.",
                )
            with c2:
                sex = st.selectbox(
                    "Sex *", SEX_OPTIONS, help="Required.",
                    index=SEX_OPTIONS.index(values["sex"])
                    if values["sex"] in SEX_OPTIONS else 0,
                )

        with st.container(key="ha_card_symptoms"):
            _group("report", "Symptoms",
                   "Describe the current complaint in the patient's own terms.")
            symptoms = st.text_area(
                "Symptom description", value=values["symptoms"], height=120,
                placeholder="Describe the symptoms, their location and intensity.",
            )
            c1, c2 = st.columns(2)
            with c1:
                duration = st.text_input(
                    "Symptom duration", value=values["duration"],
                    placeholder="For example: 3 days",
                )
            with c2:
                additional_context = st.text_input(
                    "Additional information", value=values["additional_context"],
                    placeholder="Relevant context, triggers or recent events",
                )

        with st.container(key="ha_card_history"):
            _group("recommendation", "Medical History and Medications",
                   "Separate multiple entries with commas.")
            c1, c2 = st.columns(2)
            with c1:
                medical_history = st.text_area(
                    "Previous conditions", value=values["medical_history"],
                    placeholder="For example: hypertension, type 2 diabetes",
                )
            with c2:
                medications = st.text_area(
                    "Current medications", value=values["medications"],
                    placeholder="For example: metformin 850 mg, losartan 50 mg",
                )

        _, right = st.columns([3, 1.3])
        with right:
            submitted = st.form_submit_button(
                "Continue to laboratory results", type="primary",
                use_container_width=True,
            )

    if submitted:
        st.session_state[STATE_KEY] = {
            "age": int(age),
            "sex": sex,
            "symptoms": symptoms,
            "duration": duration,
            "additional_context": additional_context,
            "medical_history": medical_history,
            "medications": medications,
        }
        return True
    return False


def _split_list(text: str) -> list[str]:
    return [x.strip() for x in (text or "").split(",") if x.strip()]


def build_patient_payload(values: dict, laboratory_results: list[dict]) -> dict:
    """Assemble the payload with the original form's schema."""
    age = values.get("age") or 0
    sex = values.get("sex") or "Not specified"
    return {
        "demographics": {
            "age": age if age > 0 else None,
            "sex": None if sex == "Not specified" else sex,
        },
        "symptoms": {
            "description": (values.get("symptoms") or "").strip() or None,
            "duration": (values.get("duration") or "").strip() or None,
            "additional_context": (values.get("additional_context") or "").strip() or None,
        },
        "medical_history": _split_list(values.get("medical_history", "")),
        "medications": _split_list(values.get("medications", "")),
        "laboratory_results": laboratory_results,
    }
