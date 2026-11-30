"""
Stage A.2 - Laboratory results form.

Frontend checks (same rules as the original form):
  - fully empty rows are ignored,
  - Test, Value and Unit are required for any non-empty row,
  - Value must be numeric,
  - Date is optional.
Reference interval bounds (Ref. low / Ref. high) are optional and must be
numeric when provided. Full validation (dates, interval consistency, types,
completeness) is performed by the Input Validator Agent in the backend.

Each result is sent as:
    {"test": str, "value": float, "unit": str, "date": str | None,
     "reference_interval": {"lower": float | None, "upper": float | None} | None}
"""

import math

import pandas as pd
import streamlit as st

from components.ui import html, icon

COLUMNS = ["Test", "Value", "Unit", "Ref. low", "Ref. high", "Date"]
STATE_KEY = "ha_labs"


def _empty_rows() -> list[dict]:
    return [{c: "" for c in COLUMNS}]


def get_lab_rows() -> list[dict]:
    if STATE_KEY not in st.session_state:
        st.session_state[STATE_KEY] = _empty_rows()
    return st.session_state[STATE_KEY]


def reset_lab_rows() -> None:
    st.session_state[STATE_KEY] = _empty_rows()


def _clean(value) -> str:
    """Normalize a cell: None / NaN (new editor rows) become ''."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def parse_laboratory_rows(rows: list[dict]) -> tuple[list[dict], list[str]]:
    """Return (laboratory_results, errors) using the original rules."""
    results, errors = [], []
    for index, row in enumerate(rows, start=1):
        test = _clean(row.get("Test"))
        value = _clean(row.get("Value"))
        unit = _clean(row.get("Unit"))
        date = _clean(row.get("Date"))
        ref_low = _clean(row.get("Ref. low"))
        ref_high = _clean(row.get("Ref. high"))

        if not any([test, value, unit, date, ref_low, ref_high]):
            continue

        if not test or not value or not unit:
            missing = [n for n, v in (("Test", test), ("Value", value), ("Unit", unit)) if not v]
            errors.append(f"Row {index}: complete the required field(s) {', '.join(missing)}.")
            continue

        try:
            numeric_value = float(value)
        except ValueError:
            errors.append(f"Row {index}: invalid laboratory value '{value}'. Use a number.")
            continue

        bounds = {}
        bad_bound = False
        for key, raw in (("lower", ref_low), ("upper", ref_high)):
            if not raw:
                bounds[key] = None
                continue
            try:
                bounds[key] = float(raw)
            except ValueError:
                errors.append(f"Row {index}: invalid reference interval bound '{raw}'. "
                              "Use a number.")
                bad_bound = True
        if bad_bound:
            continue

        results.append({
            "test": test,
            "value": numeric_value,
            "unit": unit,
            "date": date or None,
            "reference_interval": bounds if any(v is not None for v in bounds.values())
            else None,
        })
    return results, errors


def render_laboratory_form() -> str | None:
    """Render the laboratory editor.

    Returns "back", "next" or None. Edited rows are persisted in session state
    on either action so no data is lost when moving between stages.
    """
    rows = get_lab_rows()

    with st.form("laboratory_results_form", border=False):
        with st.container(key="ha_card_labs"):
            html(f"""
                <div class="ha-form-group-head">
                    {icon("laboratory", "ha-form-group-icon")}
                    <div>
                        <div class="ha-form-group-title">Laboratory Results</div>
                        <div class="ha-form-group-desc">
                            Add one row per measurement. Fields marked
                            <span class="ha-required">*</span> are required for each row
                            you fill in. Use the row controls to add or delete rows.
                        </div>
                    </div>
                </div>
            """)

            edited = st.data_editor(
                pd.DataFrame(rows, columns=COLUMNS),
                num_rows="dynamic",
                use_container_width=True,
                hide_index=True,
                key="laboratory_editor",
                column_config={
                    "Test": st.column_config.TextColumn(
                        "Test *", help="Laboratory test name, e.g. Creatinine",
                        width="medium"),
                    "Value": st.column_config.TextColumn(
                        "Value *", help="Numeric result, e.g. 1.2"),
                    "Unit": st.column_config.TextColumn(
                        "Unit *", help="Measurement unit, e.g. mg/dL"),
                    "Ref. low": st.column_config.TextColumn(
                        "Ref. low", help="Optional. Lower bound of the reference "
                                         "interval printed on the lab report"),
                    "Ref. high": st.column_config.TextColumn(
                        "Ref. high", help="Optional. Upper bound of the reference "
                                          "interval printed on the lab report"),
                    "Date": st.column_config.TextColumn(
                        "Date", help="Optional. Recommended format: YYYY-MM-DD"),
                },
            )
            html('<div class="ha-hint">Laboratory results are optional, but rows '
                 'that are started must be completed. Reference intervals are '
                 'optional and recommended.</div>')

        left, _, right = st.columns([1.1, 2, 1.3])
        with left:
            back = st.form_submit_button("Back to patient information",
                                         use_container_width=True)
        with right:
            nxt = st.form_submit_button("Continue to review", type="primary",
                                        use_container_width=True)

    if back or nxt:
        st.session_state[STATE_KEY] = [
            {c: _clean(r.get(c)) for c in COLUMNS}
            for r in edited.to_dict("records")
        ] or _empty_rows()
        return "back" if back else "next"
    return None
