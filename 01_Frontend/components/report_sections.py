"""
Readable sections of the HealthAssist report.

Every function here turns ONE part of the workflow output into plain-language
HTML. Nothing is added or inferred: when a value is missing it is shown as
"Not provided" / "Not returned". The builders return strings (testable without
Streamlit); report_view.py places them on the page.

    overview_html       urgency, assessment area, abnormal values, professional
    explanations_html   what the abnormal values can be associated with (+ sources)
    recommendations_html next steps, recommended professional, missing information
    lab_table_html      every laboratory value with range and status
    sources_html        retrieved MedlinePlus passages
    patient_html        submitted data and symptoms identified in the description
    workflow_html       how the workflow reached the result (validation, route, check)
"""

from __future__ import annotations

from html import escape
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Plain-language labels (definitions as documented in the README)
# ---------------------------------------------------------------------------
URGENCY = {
    "emergency": ("Emergency", "Seek emergency care now.", "danger"),
    "prompt": ("Prompt", "See a doctor within the next few days.", "warning"),
    "routine": ("Routine", "Discuss these results at your next regular appointment.", "success"),
}
ROUTES = {
    "RENAL": "Kidney (renal) values",
    "HEPATIC": "Liver (hepatic) values",
    "EMERGENCY": "Warning signs found",
    "NEEDS_INFO": "More information needed",
}
FLAGS = {"high": ("High", "high"), "low": ("Low", "low"),
         "normal": ("Normal", "normal"), "unknown": ("Not interpreted", "unknown")}
SEVERITY = {"none": "", "mild": "Slightly outside the range",
            "marked": "Far outside the range", "critical": "Critical value"}
DECIDED_BY = {"rule": "Safety rules", "llm": "Language model (checked against the lab values)",
              "rule_fallback": "Severity rules"}
GENERATED_BY = {"llm": "Local language model, grounded in the retrieved sources",
                "template": "Template (the language model was not available)",
                "rule": "Fixed safety text (no language model)"}


def _e(value: Any) -> str:
    return escape("" if value is None else str(value))


def _num(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:g}"
    return _e(value)


def _value(item: Any) -> Any:
    """SourcedValue dict -> its value; plain values unchanged."""
    if isinstance(item, dict) and "value" in item:
        return item["value"]
    return item


def _list(items: List[str], css: str = "ha-clean-list", ordered: bool = False) -> str:
    tag = "ol" if ordered else "ul"
    rows = "".join(f"<li>{_e(i)}</li>" for i in items if i not in (None, ""))
    return f'<{tag} class="{css}">{rows}</{tag}>' if rows else ""


def _muted(text: str) -> str:
    return f'<p class="ha-muted-text">{_e(text)}</p>'


def _block(title: str, body: str) -> str:
    return f'<div class="ha-sub"><div class="ha-sub-title">{_e(title)}</div>{body}</div>'


def _paragraphs(text: str) -> str:
    parts = [p.strip() for p in (text or "").split("\n") if p.strip()]
    return "".join(f"<p>{_e(p)}</p>" for p in parts)


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------
def get(data: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def findings(data: Dict[str, Any]) -> List[dict]:
    return [f for f in get(data, "laboratory_analysis").get("findings") or []
            if isinstance(f, dict)]


def abnormal(data: Dict[str, Any]) -> List[dict]:
    return [f for f in findings(data) if f.get("flag") in ("high", "low")]


def evidence_by_id(data: Dict[str, Any]) -> Dict[str, dict]:
    return {c.get("source_id"): c for c in data.get("retrieved_evidence") or []
            if isinstance(c, dict) and c.get("source_id")}


def source_link(source_id: str, evidence: Dict[str, dict]) -> str:
    chunk = evidence.get(source_id)
    if not chunk:
        return f'<span class="ha-chip">{_e(source_id)}</span>'
    label = f"{_e(source_id)} &middot; {_e(chunk.get('title'))}"
    url = chunk.get("url") or ""
    if url.startswith(("http://", "https://")):
        return (f'<a class="ha-chip ha-chip-link" href="{escape(url, quote=True)}" '
                f'target="_blank" rel="noopener noreferrer">{label}</a>')
    return f'<span class="ha-chip">{label}</span>'


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------
def overview_html(data: Dict[str, Any]) -> str:
    report = get(data, "final_report")
    safety = get(data, "safety_screening")
    urgency = (report.get("urgency_level") or safety.get("urgency_level") or "").lower()
    label, meaning, tone = URGENCY.get(urgency, (urgency.capitalize() or "Not returned",
                                                 "", "neutral"))
    route = report.get("route") or get(data, "triage").get("route") or ""
    professional = get(report, "recommendations").get("recommended_professional")
    n_abnormal, n_total = len(abnormal(data)), len(findings(data))

    tiles = f"""
<div class="ha-ov-grid">
<div class="ha-ov-tile ha-ov-urgency ha-tone-{tone}">
<div class="ha-ov-label">Urgency level</div>
<div class="ha-ov-value">{_e(label)}</div>
<div class="ha-ov-help">{_e(meaning)}</div>
</div>
<div class="ha-ov-tile">
<div class="ha-ov-label">Assessment area</div>
<div class="ha-ov-value ha-ov-value-sm">{_e(ROUTES.get(route, route or "Not returned"))}</div>
</div>
<div class="ha-ov-tile">
<div class="ha-ov-label">Values outside the range</div>
<div class="ha-ov-value">{n_abnormal} <span class="ha-ov-of">of {n_total}</span></div>
<div class="ha-ov-help">interpreted kidney and liver values</div>
</div>
<div class="ha-ov-tile">
<div class="ha-ov-label">Recommended professional</div>
<div class="ha-ov-value ha-ov-value-sm">{_e(professional or "Not returned")}</div>
</div>
</div>"""

    red_flags = safety.get("red_flags") or []
    flags = ""
    if red_flags:
        flags = ('<div class="ha-ov-flags"><strong>Warning signs found</strong>'
                 + _list(red_flags) + "</div>")
    summary = report.get("clinical_integration")
    summary_html = (f'<div class="ha-ov-summary"><div class="ha-sub-title">Summary</div>'
                    f'<p>{_e(summary)}</p></div>') if summary else ""
    return tiles + flags + summary_html


# ---------------------------------------------------------------------------
# Explanations and recommendations
# ---------------------------------------------------------------------------
def explanations_html(data: Dict[str, Any]) -> str:
    report = get(data, "final_report")
    evidence = evidence_by_id(data)
    items = [e for e in report.get("explanations") or [] if isinstance(e, dict)]
    if not items:
        if report.get("route") in ("EMERGENCY", "NEEDS_INFO"):
            return _muted("No explanations are generated for this route; see the "
                          "recommendations below.")
        return _muted("No explanation could be supported by the retrieved sources.")
    cards = []
    for item in items:
        sources = "".join(source_link(s, evidence) for s in item.get("source_ids") or [])
        cards.append(f"""
<div class="ha-expl">
<div class="ha-expl-finding">{_e(item.get("finding"))}</div>
<p class="ha-expl-text">{_e(item.get("explanation"))}</p>
<div class="ha-expl-sources"><span>Sources:</span>{sources or '<span class="ha-muted-text">none</span>'}</div>
</div>""")
    return "".join(cards)


def recommendations_html(data: Dict[str, Any]) -> str:
    rec = get(get(data, "final_report"), "recommendations")
    parts = [_block("Recommended professional",
                    f"<p>{_e(rec.get('recommended_professional') or 'Not returned')}</p>")]
    steps = rec.get("next_steps") or []
    parts.append(_block("Next steps", _list(steps, ordered=True) or _muted("None returned.")))
    missing = rec.get("missing_information") or []
    if missing:
        parts.append(_block("Information that would improve the assessment", _list(missing)))
    return "".join(parts)


# ---------------------------------------------------------------------------
# Laboratory values
# ---------------------------------------------------------------------------
def lab_table_html(data: Dict[str, Any]) -> str:
    rows = []
    for f in findings(data):
        flag_label, flag_css = FLAGS.get(f.get("flag"), (f.get("flag") or "", "unknown"))
        severity = SEVERITY.get(f.get("severity") or "none", "")
        note = f'<div class="ha-lab-note">{_e(f.get("note"))}</div>' if f.get("note") else ""
        rows.append(f"""<tr>
<td><strong>{_e(f.get("test"))}</strong>{note}</td>
<td class="ha-num">{_num(f.get("value"))} {_e(f.get("unit"))}</td>
<td>{_e(f.get("reference_range") or "-")}</td>
<td><span class="ha-status ha-status-{flag_css}">{_e(flag_label)}</span></td>
<td>{_e(severity)}</td>
</tr>""")
    out = ""
    if rows:
        out = ('<div class="ha-table-wrap"><table class="ha-lab-table"><thead><tr>'
               "<th>Test</th><th>Your value</th><th>Reference range</th><th>Result</th>"
               "<th>How far</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")
    else:
        out = _muted("No kidney or liver values were interpreted.")
    others = get(data, "laboratory_analysis").get("out_of_scope_tests") or []
    if others:
        out += ('<div class="ha-note-box"><strong>Not interpreted:</strong> '
                f'{_e(", ".join(others))}. HealthAssist only interprets kidney tests '
                "(creatinine, BUN, eGFR, potassium, sodium) and liver tests (ALT, AST, ALP, "
                "bilirubin, albumin).</div>")
    out += ('<p class="ha-muted-text">Reference ranges are general adult ranges from '
            "MedlinePlus unless you entered your laboratory's own range (marked "
            '"reported"). The status is calculated by fixed rules, not by the language '
            "model.</p>")
    return out


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
def sources_html(data: Dict[str, Any]) -> str:
    chunks = [c for c in data.get("retrieved_evidence") or [] if isinstance(c, dict)]
    if not chunks:
        return _muted("No sources were retrieved for this report.")
    cited: Dict[str, List[str]] = {}
    for exp in get(data, "final_report").get("explanations") or []:
        for sid in (exp or {}).get("source_ids") or []:
            cited.setdefault(sid, []).append(exp.get("finding") or "")
    items = []
    for c in chunks:
        sid = c.get("source_id") or ""
        url = c.get("url") or ""
        title = _e(c.get("title") or "Source")
        if url.startswith(("http://", "https://")):
            title = (f'<a href="{escape(url, quote=True)}" target="_blank" '
                     f'rel="noopener noreferrer">{title}</a>')
        score = c.get("score")
        meta = [f"MedlinePlus &middot; {_e((c.get('system') or '').capitalize())}"]
        if isinstance(score, (int, float)):
            meta.append(f"similarity {score:.2f}")
        used = cited.get(sid)
        meta.append("cited for: " + _e("; ".join(used)) if used else "not cited in the report")
        items.append(f"""
<div class="ha-src">
<div class="ha-src-head"><span class="ha-src-id">{_e(sid)}</span>
<div><div class="ha-src-title">{title}</div>
<div class="ha-src-meta">{" &middot; ".join(meta)}</div></div></div>
<details class="ha-src-details"><summary>Show the retrieved passage</summary>
<div class="ha-src-text">{_paragraphs(c.get("text") or "")}</div></details>
</div>""")
    return "".join(items)


# ---------------------------------------------------------------------------
# Patient information
# ---------------------------------------------------------------------------
def patient_html(data: Dict[str, Any], payload: Optional[dict] = None) -> str:
    summary = get(data, "patient_summary")
    submitted = payload or data.get("patient_data") or {}
    demo = summary.get("demographics") or {}
    sym = summary.get("symptoms") or {}
    sub_demo = submitted.get("demographics") or {}
    sub_sym = submitted.get("symptoms") or {}

    def kv(label: str, value: Any) -> str:
        shown = _e(value) if value not in (None, "", []) else \
            '<span class="ha-muted">Not provided</span>'
        return f'<div class="ha-kv"><span>{_e(label)}</span><span>{shown}</span></div>'

    history = [_value(h.get("condition")) for h in summary.get("medical_history") or []
               if isinstance(h, dict)] or submitted.get("medical_history") or []
    meds = [_value(m.get("reported")) for m in summary.get("medications") or []
            if isinstance(m, dict)] or submitted.get("medications") or []
    grid = ('<div class="ha-kv-grid">'
            + kv("Age", _value(demo.get("age")) or sub_demo.get("age"))
            + kv("Sex", _value(demo.get("sex")) or sub_demo.get("sex"))
            + kv("Age group", _value(demo.get("age_group")))
            + kv("Symptom duration", _value(sym.get("duration")) or sub_sym.get("duration"))
            + kv("Previous conditions", ", ".join(str(h) for h in history))
            + kv("Current medications", ", ".join(str(m) for m in meds))
            + "</div>")

    description = _value(sym.get("reported_description")) or sub_sym.get("description")
    parts = [grid]
    if description:
        parts.append(_block("Your description",
                            f'<blockquote class="ha-quote">{_e(description)}</blockquote>'))
    extra = _value(sym.get("additional_context")) or sub_sym.get("additional_context")
    if extra:
        parts.append(_block("Additional information", f"<p>{_e(extra)}</p>"))

    extracted = [s for s in sym.get("extracted_symptoms") or [] if isinstance(s, dict)]
    if extracted:
        rows = "".join(f"""<tr>
<td><strong>{_e(s.get("name"))}</strong></td>
<td>{'<span class="ha-status ha-status-normal">Absent</span>' if s.get("negated") else '<span class="ha-status ha-status-high">Present</span>'}</td>
<td>{_e(s.get("body_site") or "-")}</td><td>{_e(s.get("timing") or "-")}</td>
<td>{_e(s.get("severity") or "-")}</td>
<td class="ha-words">"{_e(s.get("source_text"))}"</td></tr>""" for s in extracted)
        parts.append(_block(
            "Symptoms identified in your description",
            '<div class="ha-table-wrap"><table class="ha-lab-table"><thead><tr>'
            "<th>Symptom</th><th>Mentioned as</th><th>Body site</th><th>Timing</th>"
            "<th>Intensity</th><th>Your words</th></tr></thead><tbody>" + rows
            + "</tbody></table></div>"
            + '<p class="ha-muted-text">Identified by the local language model and kept '
              "only when your exact words appear in the description.</p>"))
    elif sym.get("extraction_note"):
        parts.append(_block("Symptoms identified in your description",
                            _muted(sym["extraction_note"])))

    gaps = [g.get("message") for g in summary.get("data_gaps") or [] if isinstance(g, dict)]
    if gaps:
        parts.append(_block("Information not provided", _list(gaps)))
    return "".join(parts)


# ---------------------------------------------------------------------------
# Workflow details
# ---------------------------------------------------------------------------
def workflow_html(data: Dict[str, Any]) -> str:
    validation = get(data, "validation")
    triage = get(data, "triage")
    check = get(data, "evidence_check")
    report = get(data, "final_report")
    summary = get(data, "patient_summary")

    steps = []
    if validation:
        steps.append(("Input validation", f"{_e((validation.get('status') or '').capitalize())}"
                      f" &middot; {_e(validation.get('message'))}"))
    if summary:
        model = summary.get("llm_model")
        steps.append(("Symptom extraction",
                      f"Model: {_e(model)}" if model else "Language model not used"))
    if triage:
        text = (f"Route: {_e(ROUTES.get(triage.get('route'), triage.get('route')))} &middot; "
                f"decided by: {_e(DECIDED_BY.get(triage.get('decided_by'), triage.get('decided_by')))}"
                f"<br>{_e(triage.get('reason'))}")
        if triage.get("llm_route") and triage.get("llm_route") != triage.get("route"):
            text += f"<br>The language model proposed {_e(triage.get('llm_route'))}; it was rejected."
        steps.append(("Triage", text))
    if data.get("retrieved_evidence") is not None and report.get("route") in ("RENAL", "HEPATIC"):
        steps.append(("Evidence retrieval",
                      f"{len(data.get('retrieved_evidence') or [])} MedlinePlus passage(s) retrieved"))
    if report:
        steps.append(("Report", _e(GENERATED_BY.get(report.get("generated_by"),
                                                     report.get("generated_by")))))
    if check:
        attempts = data.get("report_attempts") or check.get("attempt")
        text = ("All citations point to retrieved sources" if check.get("passed")
                else "Some citations could not be verified")
        text += f" &middot; attempts: {_e(attempts)}"
        problems = check.get("problems") or []
        if problems:
            text += _list(problems)
        steps.append(("Citation check", text))
    if not steps:
        return _muted("No workflow details were returned.")
    rows = "".join(f'<li><span class="ha-wf-step">{_e(name)}</span>'
                   f'<span class="ha-wf-text">{text}</span></li>' for name, text in steps)
    return f'<ol class="ha-wf-list">{rows}</ol>'
