
import streamlit as st

from components.styles import load_css
from components.home import render_home
from components.patient_form import render_patient_form
from components.patient_information import render_patient_information
from components.agent_response import render_agent_response

# ---------------------------------------------------------
# APPLICATION CONFIGURATION
# ---------------------------------------------------------
st.set_page_config(
    page_title="HealthAssist",
    page_icon="🩺",
    layout="wide"
)

# Load centralized CSS
load_css()

# ---------------------------------------------------------
# SIDEBAR NAVIGATION
# ---------------------------------------------------------
st.sidebar.title("HealthAssist")
st.sidebar.caption("Multi-Agent Clinical Support")

page = st.sidebar.radio(
    "Navigation",
    ["Home", "Patient Assessment"]
)

# ---------------------------------------------------------
# HOME PAGE
# ---------------------------------------------------------
if page == "Home":
    render_home()

# ---------------------------------------------------------
# PATIENT ASSESSMENT PAGE
# ---------------------------------------------------------
elif page == "Patient Assessment":

    st.title("Patient Assessment")
    st.caption(
        "Enter patient information for laboratory interpretation "
        "and urgency triage."
    )

    # Collect patient information
    patient_data = render_patient_form()

    if patient_data is not None:
        st.session_state["patient_data"] = patient_data
        st.session_state["agent_result"] = None

    # Retrieve submitted information
    current_patient = st.session_state.get("patient_data")

    st.divider()

    # Display input and agent response
    col1, col2 = st.columns(2)

    with col1:
        render_patient_information(current_patient)

    with col2:
        render_agent_response(
            st.session_state.get("agent_result")
        )
