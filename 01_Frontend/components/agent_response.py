import streamlit as st

def render_agent_response(agent_result):

    st.header("Patient Data Agent Response")

    if agent_result is None:
        st.info("The agent has not processed any information yet.")
        return

    st.success("Patient information processed.")

    st.json(agent_result)