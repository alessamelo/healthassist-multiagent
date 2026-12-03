"""
Stage C - Clinical support report.

Renders ONLY what the workflow returned, in plain language:
  1. an "at a glance" overview (urgency, assessment area, abnormal values,
     recommended professional, summary, warning signs),
  2. one tab per topic (results and recommendations, laboratory values,
     medical sources, patient information, how the report was made),
  3. the follow-up chat with conversation memory, always visible below.
The HTML of each part is built in components/report_sections.py. Outputs
without a final report fall back to the generic section layout
(config.py -> REPORT_SECTIONS); missing data is never invented.
"""

import json
from datetime import datetime
from html import escape

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import config
from components import report_sections as sections
from components.follow_up_chat import render_follow_up_chat
from components.ui import callout, disclaimer, html, icon

SCALARS = (str, int, float, bool)

EVIDENCE_TEXT_KEYS = ["content", "text", "excerpt", "snippet", "page_content",
                      "passage", "chunk", "summary"]
EVIDENCE_TITLE_KEYS = ["title", "source", "document", "reference", "citation",
                       "name", "file"]
EVIDENCE_URL_KEYS = ["url", "link", "source_url", "doi_url"]
EVIDENCE_META_KEYS = ["page", "section", "authors", "year", "publisher",
                      "score", "relevance", "relevance_score"]
URGENCY_KEYS = ["urgency_level", "urgency", "triage_level", "risk_level",
                "severity", "priority"]

BADGES = {
    "agent": ("AI-generated interpretation", "ha-badge-agent"),
    "evidence": ("Retrieved evidence", "ha-badge-evidence"),
    "safety": ("Safety screening output", "ha-badge-safety"),
    "submitted": ("Submitted data", "ha-badge-submitted"),
    "rules": ("Produced by fixed rules", "ha-badge-rules"),
    "workflow": ("Workflow trace", "ha-badge-submitted"),
}


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------
def _label(key: str) -> str:
    return str(key).replace("_", " ").strip().capitalize()


def _is_empty(value) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _fmt(value) -> str:
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def _flatten_result(result) -> dict:
    """Merge a nested report container (e.g. state['final_report']) into the
    top-level state so its fields can be matched to report sections."""
    if not isinstance(result, dict):
        return {"output": result}
    data = dict(result)
    for key in config.REPORT_CONTAINER_KEYS:
        inner = data.get(key)
        if isinstance(inner, dict):
            data.pop(key)
            data = {**data, **inner}
    return data


def _section_header(icon_name: str, title: str, kind: str) -> None:
    text, css = BADGES[kind]
    html(f"""
        <div class="ha-report-head">
            <div class="ha-report-head-left">
                {icon(icon_name, "ha-report-icon")}
                <h3 class="ha-report-title">{escape(title)}</h3>
            </div>
            <span class="ha-badge {css}">{text}</span>
        </div>
    """)


# ---------------------------------------------------------------------------
# GENERIC VALUE RENDERING
# ---------------------------------------------------------------------------
def _render_value(value, kind: str, depth: int = 0) -> None:
    if _is_empty(value):
        st.caption("No content returned.")
        return

    if isinstance(value, SCALARS):
        st.markdown(_fmt(value))
        return

    if isinstance(value, list):
        if all(isinstance(v, SCALARS) for v in value):
            if kind == "safety":
                _render_flags(value)
            else:
                st.markdown("\n".join(f"- {_fmt(v)}" for v in value))
            return
        if kind == "evidence" and all(isinstance(v, dict) for v in value):
            for i, item in enumerate(value, start=1):
                _render_evidence_item(item, i)
            return
        if all(isinstance(v, dict) for v in value) and all(
            isinstance(x, SCALARS) or x is None for v in value for x in v.values()
        ):
            st.dataframe(pd.DataFrame(value), hide_index=True,
                         use_container_width=True)
            return
        for item in value:
            with st.container(key=None):
                _render_value(item, kind, depth + 1)
        return

    if isinstance(value, dict):
        for key, val in value.items():
            if _is_empty(val):
                continue
            if isinstance(val, SCALARS):
                st.markdown(f"**{_label(key)}:** {_fmt(val)}")
            else:
                st.markdown(f"**{_label(key)}**")
                sub_kind = "evidence" if kind == "evidence" or key in (
                    "sources", "references", "citations", "evidence",
                    "retrieved_documents") else kind
                _render_value(val, sub_kind, depth + 1)
        return

    st.markdown(_fmt(value))


def _render_flags(flags: list) -> None:
    items = "".join(
        f'<li>{icon("alert", "ha-flag-icon")}<span>{escape(_fmt(f))}</span></li>'
        for f in flags
    )
    html(f'<ul class="ha-flag-list">{items}</ul>')


def _render_evidence_item(item: dict, index: int) -> None:
    merged = dict(item)
    if isinstance(item.get("metadata"), dict):
        merged = {**item["metadata"], **{k: v for k, v in item.items() if k != "metadata"}}

    text = next((merged[k] for k in EVIDENCE_TEXT_KEYS
                 if isinstance(merged.get(k), str) and merged[k].strip()), None)
    title = next((merged[k] for k in EVIDENCE_TITLE_KEYS
                  if isinstance(merged.get(k), str) and merged[k].strip()), None)
    url = next((merged[k] for k in EVIDENCE_URL_KEYS
                if isinstance(merged.get(k), str)
                and merged[k].startswith(("http://", "https://"))), None)
    meta = [f"{_label(k)}: {escape(_fmt(merged[k]))}"
            for k in EVIDENCE_META_KEYS if merged.get(k) not in (None, "")]

    used = set(EVIDENCE_TEXT_KEYS + EVIDENCE_TITLE_KEYS + EVIDENCE_URL_KEYS
               + EVIDENCE_META_KEYS + ["metadata"])
    extra = {k: v for k, v in merged.items() if k not in used and not _is_empty(v)}

    title_html = escape(title) if title else "Source not specified"
    if url:
        title_html = (f'<a href="{escape(url, quote=True)}" target="_blank" '
                      f'rel="noopener noreferrer">{title_html}</a>')
    text_html = f'<blockquote class="ha-evidence-text">{escape(text)}</blockquote>' if text else ""
    meta_html = f'<div class="ha-evidence-meta">{" &middot; ".join(meta)}</div>' if meta else ""

    html(f"""
        <div class="ha-evidence-item">
            <div class="ha-evidence-index">[{index}]</div>
            <div class="ha-evidence-body">
                {text_html}
                <div class="ha-evidence-cite">{title_html}</div>
                {meta_html}
            </div>
        </div>
    """)
    if extra:
        with st.expander(f"Additional fields for source [{index}]"):
            st.json(extra)


def _render_urgency(value: dict) -> str | None:
    """Show the urgency level as a highlighted pill; returns the key used."""
    for key in URGENCY_KEYS:
        if isinstance(value.get(key), str) and value[key].strip():
            html(f"""
                <div class="ha-urgency">
                    <span class="ha-urgency-label">{escape(_label(key))}</span>
                    <span class="ha-urgency-value">{escape(value[key])}</span>
                </div>
            """)
            return key
    return None


# ---------------------------------------------------------------------------
# SUBMITTED DATA SUMMARY (also used on the review step)
# ---------------------------------------------------------------------------
def render_submitted_summary(payload: dict) -> None:
    demo = payload.get("demographics", {})
    sym = payload.get("symptoms", {})

    def row(label, value):
        shown = escape(value) if value else '<span class="ha-muted">Not provided</span>'
        return f'<div class="ha-kv"><span>{label}</span><span>{shown}</span></div>'

    html(f"""
        <div class="ha-kv-grid">
            {row("Age", str(demo.get("age")) if demo.get("age") else "")}
            {row("Sex", demo.get("sex") or "")}
            {row("Symptom duration", sym.get("duration") or "")}
            {row("Previous conditions", ", ".join(payload.get("medical_history", [])))}
            {row("Current medications", ", ".join(payload.get("medications", [])))}
            {row("Additional information", sym.get("additional_context") or "")}
        </div>
    """)
    st.markdown("**Symptom description**")
    if sym.get("description"):
        st.text(sym["description"])
    else:
        st.caption("Not provided")

    labs = payload.get("laboratory_results", [])
    st.markdown("**Laboratory results**")
    if labs:
        def _interval(ri):
            if not isinstance(ri, dict):
                return ""
            low, high = ri.get("lower"), ri.get("upper")
            low = "" if low is None else f"{low:g}"
            high = "" if high is None else f"{high:g}"
            return f"{low} - {high}".strip(" -") if (low and high) else (
                f">= {low}" if low else (f"<= {high}" if high else ""))
        df = pd.DataFrame([{
            "Test": r.get("test"), "Value": r.get("value"), "Unit": r.get("unit"),
            "Reference interval": _interval(r.get("reference_interval")),
            "Date": r.get("date") or "",
        } for r in labs])
        st.dataframe(df, hide_index=True, use_container_width=True)
    else:
        st.caption("No laboratory results provided")


# ---------------------------------------------------------------------------
# PRINT
# ---------------------------------------------------------------------------
def _print_button() -> None:
    components.html(
        """
        <style>
          button{width:100%;height:40px;border-radius:8px;cursor:pointer;
            font:600 14px "Segoe UI",Helvetica,Arial,sans-serif;
            color:#0A2A5E;background:#fff;border:1px solid #C7D3E3}
          button:hover{border-color:#0A2A5E;background:#F2F6FB}
          body{margin:0}
        </style>
        <button onclick="window.parent.print()">Print report</button>
        """,
        height=42,
    )


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------
TAB_LABELS = ["Results and recommendations", "Laboratory values", "Medical sources",
              "Patient information", "How this report was made"]


def _card(key: str, icon_name: str, title: str, kind: str, body_html: str) -> None:
    with st.container(key=key):
        _section_header(icon_name, title, kind)
        html(body_html)


def render_report(result, payload: dict, finished_at: float | None,
                  on_new, on_edit, report_id: str | None = None) -> None:
    data = result if isinstance(result, dict) else {}
    generated = datetime.fromtimestamp(finished_at).strftime("%Y-%m-%d %H:%M") \
        if finished_at else ""

    html(f"""
        <div class="ha-report-banner">
            <div>
                <div class="ha-eyebrow">Preliminary clinical support report</div>
                <h2 class="ha-report-banner-title">HealthAssist Report</h2>
                <div class="ha-report-banner-meta">Generated {escape(generated)}
                    &middot; Content produced by the multi-agent workflow</div>
            </div>
            {icon("report", "ha-report-banner-icon")}
        </div>
    """)

    with st.container(key="ha_actions_report"):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.button("New assessment", on_click=on_new,
                      use_container_width=True, key="ha_rep_new")
        with c2:
            st.button("Edit and resubmit", on_click=on_edit,
                      use_container_width=True, key="ha_rep_edit")
        with c3:
            st.download_button(
                "Download data (JSON)",
                data=json.dumps({"submitted_data": payload,
                                 "workflow_output": result},
                                indent=2, ensure_ascii=False, default=str),
                file_name="healthassist_report.json",
                mime="application/json", use_container_width=True,
            )
        with c4:
            _print_button()

    reported_errors = data.get("errors") or data.get("error")
    if reported_errors:
        msg = reported_errors if isinstance(reported_errors, str) else \
            "; ".join(_fmt(e) for e in reported_errors) if isinstance(reported_errors, list) \
            else json.dumps(reported_errors, default=str)
        callout(escape(msg), kind="warning",
                title="The workflow reported the following issues")

    if not isinstance(data.get("final_report"), dict):
        _render_generic_report(result, payload)
    else:
        # 1. At a glance (always visible)
        with st.container(key="ha_report_overview"):
            html(sections.overview_html(data))
            html('<p class="ha-ov-chat-hint">Questions about this report? Use '
                 '<a href="#ha-followup">Ask a Follow-up Question</a> at the end of the page.</p>')

        # 2. Details, one topic per tab
        tabs = st.tabs(TAB_LABELS)
        report = data["final_report"]
        written_by = "agent" if report.get("generated_by") == "llm" else "rules"
        with tabs[0]:
            if report.get("route") not in ("EMERGENCY", "NEEDS_INFO"):
                _card("ha_report_explanations", "report", "What the abnormal values can mean",
                      written_by, sections.explanations_html(data))
            _card("ha_report_recommendations", "recommendation",
                  "Recommendations for professional evaluation", written_by,
                  sections.recommendations_html(data))
        with tabs[1]:
            _card("ha_report_laboratory", "laboratory", "Laboratory values", "rules",
                  sections.lab_table_html(data))
        with tabs[2]:
            _card("ha_report_evidence", "evidence", "Medical sources (MedlinePlus)",
                  "evidence", sections.sources_html(data))
        with tabs[3]:
            _card("ha_report_patient", "patient", "Patient information", "submitted",
                  sections.patient_html(data, payload))
        with tabs[4]:
            _card("ha_report_workflow", "agents", "How this report was made", "workflow",
                  sections.workflow_html(data))
            with st.expander("Complete workflow response (JSON)"):
                st.json(result)

    # 3. Follow-up questions about this report (conversation memory)
    render_follow_up_chat(result, report_id or f"report-{finished_at}")

    disclaimer()


# ---------------------------------------------------------------------------
# GENERIC FALLBACK (unexpected output shapes)
# ---------------------------------------------------------------------------
def _render_generic_report(result, payload: dict) -> None:
    """Fallback for outputs without a final report: every returned key is shown
    in the generic section layout (nothing is invented)."""
    data = _flatten_result(result)
    consumed: set[str] = set(config.REPORT_CONTAINER_KEYS)

    missing_sections = []

    for section in config.REPORT_SECTIONS:
        key = next((k for k in section["keys"] if k in data), None)
        value = data.get(key) if key else None
        if key:
            consumed.add(key)

        if section["id"] == "patient" and key is None:
            # No agent summary returned: show what the user submitted, labelled as such.
            with st.container(key="ha_report_patient"):
                _section_header(section["icon"], section["title"], "submitted")
                render_submitted_summary(payload)
            continue

        if key is None:
            missing_sections.append(section["title"])
            continue

        with st.container(key=f"ha_report_{section['id']}"):
            _section_header(section["icon"], section["title"], section["kind"])
            if section["kind"] == "safety":
                if isinstance(value, dict):
                    shown = _render_urgency(value)
                    if shown:
                        value = {k: v for k, v in value.items() if k != shown}
                if value == [] or value == {}:
                    callout("The safety screening returned no red flags.",
                            kind="success")
                    continue
            _render_value(value, section["kind"])

    extra = {k: v for k, v in data.items()
             if k not in consumed and k not in config.REPORT_HIDDEN_KEYS
             and not _is_empty(v)}
    if extra:
        with st.container(key="ha_report_extra"):
            _section_header("agents", "Additional Workflow Output", "agent")
            _render_value(extra, "agent")

    if missing_sections:
        html(f"""
            <div class="ha-missing">
                Sections not included in the workflow response:
                {escape(", ".join(missing_sections))}.
            </div>
        """)
