"""
HealthAssist AI section - guided interaction with the multi-agent workflow.

Stage A: patient form -> laboratory form -> review
Stage B: processing screen (real workflow status only)
Stage C: clinical support report
"""

import streamlit as st

from components.laboratory_form import (get_lab_rows, parse_laboratory_rows,
                                        render_laboratory_form, reset_lab_rows)
from components.loading_view import render_loading_view
from components.patient_form import (build_patient_payload, get_patient_values,
                                     render_patient_form, reset_patient_values)
from components.progress import render_progress
from components.report_view import render_report, render_submitted_summary
from components.validation_view import (is_validation_response,
                                        render_validation_result)
from components.ui import callout, disclaimer, footer, html, icon, page_header
from services.workflow_client import start_job

STEP_KEY = "ha_step"
JOB_KEY = "ha_job"
PAYLOAD_KEY = "ha_payload"


# ---------------------------------------------------------------------------
# STATE TRANSITIONS
# ---------------------------------------------------------------------------
def _go(step: str) -> None:
    st.session_state[STEP_KEY] = step


def _submit_analysis() -> None:
    """Start exactly one workflow job (guards against double submission)."""
    job = st.session_state.get(JOB_KEY)
    if job is not None and job.is_running:
        _go("processing")
        return
    payload = st.session_state.get(PAYLOAD_KEY)
    if payload is None:
        return
    st.session_state[JOB_KEY] = start_job(payload)
    _go("processing")


def _retry() -> None:
    st.session_state[JOB_KEY] = None
    _submit_analysis()


def _back_to_review() -> None:
    if not (st.session_state.get(JOB_KEY) and st.session_state[JOB_KEY].is_running):
        st.session_state[JOB_KEY] = None
    _go("review")


def _new_assessment() -> None:
    reset_patient_values()
    reset_lab_rows()
    st.session_state[PAYLOAD_KEY] = None
    st.session_state[JOB_KEY] = None
    _go("patient")


def _edit_and_resubmit() -> None:
    st.session_state[JOB_KEY] = None
    _go("patient")


def _edit_labs_and_resubmit() -> None:
    st.session_state[JOB_KEY] = None
    _go("laboratory")


# ---------------------------------------------------------------------------
# REVIEW STEP
# ---------------------------------------------------------------------------
def _render_review() -> None:
    values = get_patient_values()
    lab_results, lab_errors = parse_laboratory_rows(get_lab_rows())

    if lab_errors:
        callout("<br>".join(lab_errors), kind="danger",
                title="Laboratory results need attention")
        st.button("Fix laboratory results", type="primary",
                  on_click=_go, args=("laboratory",), key="ha_fix_labs")
        return

    payload = build_patient_payload(values, lab_results)
    st.session_state[PAYLOAD_KEY] = payload

    has_content = bool(payload["symptoms"]["description"] or lab_results)

    with st.container(key="ha_card_review"):
        html(f"""
            <div class="ha-form-group-head">
                {icon("check", "ha-form-group-icon")}
                <div>
                    <div class="ha-form-group-title">Review the information</div>
                    <div class="ha-form-group-desc">Confirm the data below before
                    sending it to the multi-agent workflow.</div>
                </div>
            </div>
        """)
        render_submitted_summary(payload)

    if not has_content:
        callout("Provide at least a symptom description or one laboratory result "
                "before running the analysis.", kind="warning",
                title="Not enough information")

    job = st.session_state.get(JOB_KEY)
    running = job is not None and job.is_running

    c1, c2, _, c3 = st.columns([1.1, 1.1, 0.8, 1.4])
    with c1:
        st.button("Edit patient information", on_click=_go, args=("patient",),
                  use_container_width=True, key="ha_edit_patient")
    with c2:
        st.button("Edit laboratory results", on_click=_go, args=("laboratory",),
                  use_container_width=True, key="ha_edit_labs")
    with c3:
        st.button("Run HealthAssist analysis", type="primary",
                  on_click=_submit_analysis, disabled=running or not has_content,
                  use_container_width=True, key="ha_submit")


# ---------------------------------------------------------------------------
# PAGE
# ---------------------------------------------------------------------------
def render_healthassist() -> None:
    step = st.session_state.setdefault(STEP_KEY, "patient")
    job = st.session_state.get(JOB_KEY)

    # Keep the user on the processing screen while a job is still running.
    if job is not None and job.is_running and step not in ("processing",):
        step = "processing"
        _go(step)
    if step in ("processing", "report") and job is None:
        step = "review"
        _go(step)

    page_header(
        "HealthAssist AI",
        "Patient Assessment",
        "Enter patient information and laboratory results to generate a "
        "preliminary, evidence-grounded clinical support report.",
    )
    render_progress(step)

    if step == "patient":
        if render_patient_form():
            _go("laboratory")
            st.rerun()

    elif step == "laboratory":
        action = render_laboratory_form()
        if action == "back":
            _go("patient")
            st.rerun()
        elif action == "next":
            _go("review")
            st.rerun()

    elif step == "review":
        _render_review()

    elif step == "processing":
        status = render_loading_view(job, on_retry=_retry, on_back=_back_to_review)
        if status == "succeeded":
            _go("report")
            st.rerun()

    elif step == "report":
        payload = st.session_state.get(PAYLOAD_KEY) or {}
        if is_validation_response(job.result):
            # Phase 1: the workflow returns the Input Validator response.
            render_validation_result(job.result, payload, on_new=_new_assessment,
                                     on_edit_patient=_edit_and_resubmit,
                                     on_edit_labs=_edit_labs_and_resubmit,
                                     on_retry=_retry)
        else:
            render_report(job.result, payload, job.finished_at,
                          on_new=_new_assessment, on_edit=_edit_and_resubmit,
                          report_id=job.id)

    if step in ("patient", "laboratory", "review"):
        disclaimer()
    footer()
