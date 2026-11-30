"""
Displays the PatientSummary produced by the Patient Data Agent
(04_Schemas/patient_summary_schema.py). Shows only returned values and labels
each one with its provenance: reported, extracted or inferred.
"""

from html import escape

import pandas as pd
import streamlit as st

from components.ui import callout, html, icon

PROVENANCE_LABELS = {
    "reported": "Reported",
    "extracted": "Extracted",
    "inferred": "Inferred",
}


def _chip(provenance: str, title: str = "") -> str:
    label = PROVENANCE_LABELS.get(provenance, provenance)
    tip = f' title="{escape(title, quote=True)}"' if title else ""
    return f'<span class="ha-prov ha-prov-{escape(provenance)}"{tip}>{label}</span>'


def _val(sv) -> str:
    if not sv:
        return ""
    value = sv.get("value", "")
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def _header(icon_name: str, title: str, badge: str, badge_class: str = "ha-badge-agent") -> None:
    html(f"""
        <div class="ha-report-head">
            <div class="ha-report-head-left">
                {icon(icon_name, "ha-report-icon")}
                <h3 class="ha-report-title">{escape(title)}</h3>
            </div>
            <span class="ha-badge {badge_class}">{escape(badge)}</span>
        </div>
    """)


def _kv(label: str, sv) -> str:
    if not sv:
        return (f'<div class="ha-kv"><span>{escape(label)}</span>'
                f'<span class="ha-muted">Not provided</span></div>')
    title = sv.get("rule") or ""
    return (f'<div class="ha-kv"><span>{escape(label)}</span>'
            f'<span>{escape(_val(sv))} {_chip(sv.get("provenance", ""), title)}</span></div>')


def render_patient_summary(summary: dict) -> None:
    demo = summary.get("demographics") or {}
    sym = summary.get("symptoms") or {}

    # ---------------- Overview ----------------
    with st.container(key="ha_report_ps_overview"):
        _header("patient", "Patient Clinical Context", "Patient Data Agent")
        html(f"""
            <div class="ha-prov-legend">
                {_chip("reported")} entered by the user, preserved as written
                {_chip("extracted")} taken from the user's own text
                {_chip("inferred")} derived by a documented rule
            </div>
            <p class="ha-ps-summary">{escape(summary.get("summary_text", ""))}</p>
            <div class="ha-kv-grid">
                {_kv("Age (years)", demo.get("age"))}
                {_kv("Sex", demo.get("sex"))}
                {_kv("Age group", demo.get("age_group"))}
                <div class="ha-kv"><span>Laboratory results received</span>
                    <span>{int(summary.get("laboratory_results_received", 0))}</span></div>
            </div>
        """)

    # ---------------- Symptoms ----------------
    with st.container(key="ha_report_ps_symptoms"):
        _header("report", "Reported Symptoms", "Patient-provided text", "ha-badge-submitted")
        desc = sym.get("reported_description")
        if desc:
            html(f'<blockquote class="ha-evidence-text">{escape(_val(desc))}</blockquote>')
        else:
            st.caption("No symptom description was provided.")
        html(f"""
            <div class="ha-kv-grid">
                {_kv("Symptom duration", sym.get("duration"))}
                {_kv("Additional information", sym.get("additional_context"))}
            </div>
        """)

        items = sym.get("extracted_symptoms") or []
        status = sym.get("extraction_status")
        if items:
            st.markdown("**Symptom mentions extracted from the description**")
            st.dataframe(pd.DataFrame([{
                "Symptom": i.get("name"),
                "Stated as": "absent" if i.get("negated") else "present",
                "Severity": i.get("severity") or "",
                "Timing": i.get("timing") or "",
                "Body site": i.get("body_site") or "",
                "Evidence (exact text)": i.get("source_text"),
            } for i in items]), hide_index=True, use_container_width=True)
            model = summary.get("llm_model")
            html(f'<div class="ha-hint">{_chip("extracted")} Extracted by the local language '
                 f'model{(" (" + escape(model) + ")") if model else ""}. Each item is linked to an '
                 f'exact excerpt of the description; unverifiable items are discarded.</div>')
        if sym.get("extraction_note") and status != "not_needed":
            if status in ("unavailable", "failed"):
                callout(escape(sym["extraction_note"]), kind="info")
            else:
                st.caption(sym["extraction_note"])

    # ---------------- History and medications ----------------
    history = summary.get("medical_history") or []
    meds = summary.get("medications") or []
    with st.container(key="ha_report_ps_history"):
        _header("recommendation", "Medical History and Medications",
                "Patient-provided entries", "ha-badge-submitted")
        st.markdown("**Previous conditions**")
        if history:
            st.markdown("\n".join(f"- {_val(h.get('condition'))}" for h in history))
        else:
            st.caption("None entered")
        st.markdown("**Current medications**")
        if meds:
            st.dataframe(pd.DataFrame([{
                "Reported entry": _val(m.get("reported")),
                "Name": _val(m.get("name")),
                "Dose": (f"{_val(m.get('dose'))} {_val(m.get('dose_unit'))}".strip()
                         if m.get("dose") else ""),
                "Frequency": _val(m.get("frequency")),
            } for m in meds]), hide_index=True, use_container_width=True)
            html(f'<div class="ha-hint">{_chip("extracted")} Name, dose and frequency are '
                 'extracted by pattern rules only when explicitly written in the entry.</div>')
        else:
            st.caption("None entered")

    # ---------------- Data gaps ----------------
    gaps = summary.get("data_gaps") or []
    if gaps:
        with st.container(key="ha_report_ps_gaps"):
            _header("info", "Missing or Incomplete Information",
                    f"{len(gaps)} item(s)", "ha-badge-submitted")
            rows = "".join(f"""
                <li>
                    <span class="ha-val-label">{escape(g.get("label", ""))}
                        <span class="ha-prov ha-prov-gap-{escape(g.get("importance", ""))}">
                        {escape(g.get("importance", "").capitalize())}</span></span>
                    <span class="ha-val-msg">{escape(g.get("message", ""))}</span>
                </li>
            """ for g in gaps)
            html(f'<ul class="ha-val-list">{rows}</ul>')

    notes = summary.get("processing_notes") or []
    if notes:
        with st.expander("Processing notes"):
            st.markdown("\n".join(f"- {n}" for n in notes))
