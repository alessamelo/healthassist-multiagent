import pandas as pd
import streamlit as st

def render_patient_form():

    st.header("1. Patient Information")

    with st.form("patient_input_form"):

        col1, col2 = st.columns(2)

        with col1:
            age = st.number_input(
                "Age", min_value=0, max_value=120, value=0
            )

        with col2:
            sex = st.selectbox(
                "Sex",
                ["Not specified", "Female", "Male", "Other"]
            )

        st.divider()
        st.header("2. Symptoms")

        symptoms = st.text_area(
            "Describe the symptoms",
            height=120
        )

        duration = st.text_input("Symptom duration")

        additional_context = st.text_area(
            "Additional information"
        )

        st.divider()
        st.header("3. Medical History")

        medical_history = st.text_area(
            "Previous conditions"
        )

        medications = st.text_area(
            "Current medications"
        )

        st.divider()
        st.header("4. Laboratory Results")

        initial_labs = pd.DataFrame([
            {"Test": "", "Value": "", "Unit": "", "Date": ""}
        ])

        laboratory_data = st.data_editor(
            initial_labs,
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            key="laboratory_editor"
        )

        submitted = st.form_submit_button(
            "Submit Patient Information",
            type="primary",
            use_container_width=True
        )

    if not submitted:
        return None

    laboratory_results = []

    for _, row in laboratory_data.iterrows():

        test = str(row["Test"]).strip()
        value = str(row["Value"]).strip()
        unit = str(row["Unit"]).strip()
        date = str(row["Date"]).strip()

        if not any([test, value, unit, date]):
            continue

        if not test or not value or not unit:
            st.error("Complete all required laboratory fields.")
            return None

        try:
            numeric_value = float(value)
        except ValueError:
            st.error(f"Invalid laboratory value: {value}")
            return None

        laboratory_results.append({
            "test": test,
            "value": numeric_value,
            "unit": unit,
            "date": date or None
        })

    return {
        "demographics": {
            "age": age if age > 0 else None,
            "sex": None if sex == "Not specified" else sex
        },
        "symptoms": {
            "description": symptoms.strip() or None,
            "duration": duration.strip() or None,
            "additional_context": additional_context.strip() or None
        },
        "medical_history": [
            x.strip() for x in medical_history.split(",") if x.strip()
        ],
        "medications": [
            x.strip() for x in medications.split(",") if x.strip()
        ],
        "laboratory_results": laboratory_results
    }