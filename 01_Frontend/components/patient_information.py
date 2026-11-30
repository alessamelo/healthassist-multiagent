import streamlit as st

def render_patient_information(patient_data):

    st.header("Submitted Patient Information")

    if patient_data is None:
        st.info("No patient information submitted yet.")
        return

    st.json(patient_data)