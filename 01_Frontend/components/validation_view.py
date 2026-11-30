"""
Result view for the current workflow (WorkflowResponse, see
04_Schemas/report_schema.py):
  - Input Validator Agent result (Phase 1)
  - Patient Data Agent summary, when validation passed (Phase 2)
Shows only what the backend returned.
"""

SUCCESS_STATUSES = ("validation_passed", "patient_data_completed")

from html import escape

import streamlit as st

from components.patient_summary_view import render_patient_summary
from components.report_view import render_submitted_summary
from components.ui import callout, disclaimer, html, icon


def is_validation_response(result) -> bool:
    response = result.get("response") if isinstance(result, dict) else None
    return isinstance(response, dict) and "status" in response and (
        "validation" in response or "error" in response)


def _card_header(icon_name: str, title: str, badge_text: str, badge_class: str) -> None:
    html(f"""
        <div class="ha-report-head">
            <div class="ha-report-head-left">
                {icon(icon_name, "ha-report-icon")}
                <h3 class="ha-report-title">{escape(title)}</h3>
            </div>
            <span class="ha-badge {badge_class}">{escape(badge_text)}</span>
        </div>
    """)


def _issue_table(rows, show_value: bool) -> None:
    body = []
    for r in rows:
        value = ""
        if show_value and r.get("input_value") not in (None, ""):
            value = f'<div class="ha-evidence-meta">Received: {escape(str(r["input_value"]))}</div>'
        body.append(f"""
            <li>
                <span class="ha-val-label">{escape(r.get("label") or r.get("field", ""))}</span>
                <span class="ha-val-msg">{escape(r.get("message", ""))}{value}</span>
            </li>
        """)
    html(f'<ul class="ha-val-list">{"".join(body)}</ul>')


def render_validation_result(result: dict, payload: dict, on_new, on_edit_patient,
                             on_edit_labs, on_retry) -> None:
    response = result["response"]
    status = response.get("status")
    validation = response.get("validation") or {}
    error = response.get("error")

    field_errors = validation.get("field_errors") or []
    missing = validation.get("missing_information") or []
    required_missing = [m for m in missing if m.get("required")]
    recommended_missing = [m for m in missing if not m.get("required")]
    v_status = validation.get("status")

    # ---------------- Status banner ----------------
    if status in SUCCESS_STATUSES:
        title = ("Input validated and patient information organized"
                 if status == "patient_data_completed" else "Input validation passed")
        callout(escape(response.get("message", "")) + "<br>"
                + escape(validation.get("message") or ""), kind="success", title=title)
    elif status == "validation_failed":
        title = ("Invalid information" if v_status == "invalid"
                 else "Incomplete information")
        callout(escape(response.get("message", "")), kind="danger"
                if v_status == "invalid" else "warning", title=title)
    else:
        detail = escape(response.get("message", "Unexpected workflow error."))
        if error:
            detail += (f'<br><span class="ha-muted">Node: {escape(str(error.get("node")))} '
                       f'&middot; {escape(str(error.get("error_type")))}</span>')
        callout(detail, kind="danger", title="The workflow reported an error")

    # ---------------- Actions ----------------
    with st.container(key="ha_actions_report"):
        cols = st.columns(4 if status == "error" else 3)
        with cols[0]:
            st.button("Edit patient information", on_click=on_edit_patient,
                      use_container_width=True, key="ha_val_edit_patient")
        with cols[1]:
            st.button("Edit laboratory results", on_click=on_edit_labs,
                      use_container_width=True, key="ha_val_edit_labs")
        with cols[2]:
            st.button("New assessment", on_click=on_new,
                      use_container_width=True, key="ha_val_new")
        if status == "error":
            with cols[3]:
                st.button("Retry", type="primary", on_click=on_retry,
                          use_container_width=True, key="ha_val_retry")

    # ---------------- Details ----------------
    if field_errors:
        with st.container(key="ha_report_val_errors"):
            _card_header("alert", "Invalid values", f"{len(field_errors)} to correct",
                         "ha-badge-safety")
            _issue_table(field_errors, show_value=True)

    if required_missing:
        with st.container(key="ha_report_val_missing"):
            _card_header("info", "Missing required information",
                         f"{len(required_missing)} required", "ha-badge-safety")
            _issue_table(required_missing, show_value=False)

    if recommended_missing:
        with st.container(key="ha_report_val_recommended"):
            _card_header("info", "Recommended information not provided",
                         "Does not block validation", "ha-badge-submitted")
            _issue_table(recommended_missing, show_value=False)

    patient_summary = response.get("patient_summary")
    if patient_summary:
        render_patient_summary(patient_summary)
    elif status in SUCCESS_STATUSES:
        with st.container(key="ha_report_val_data"):
            _card_header("check", "Validated Submission", "Validator output",
                         "ha-badge-agent")
            render_submitted_summary(validation.get("validated_data") or payload)

    if status in SUCCESS_STATUSES:
        callout("This version of HealthAssist validates and organizes the submitted "
                "information. Laboratory analysis, evidence retrieval, safety screening "
                "and report generation are not enabled yet.", kind="info")

    with st.expander("Complete workflow response (JSON)"):
        st.json(response)

    disclaimer()
