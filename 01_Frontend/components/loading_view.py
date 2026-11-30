"""
Stage B - Processing screen.

Shows only real information from the running WorkflowJob:
  - elapsed time,
  - graph nodes declared by the compiled workflow (if introspectable),
  - nodes the workflow has actually reported as completed.
No percentages or simulated progress are displayed.
"""

from html import escape

import streamlit as st

from components.ui import callout, html, icon

POLL_SECONDS = 1.0


def _humanize(node: str) -> str:
    return node.replace("_", " ").replace("-", " ").strip().capitalize()


def _stage_list(snapshot: dict) -> str:
    completed = snapshot["completed"]
    declared = snapshot["stages"]
    ordered = list(declared) + [n for n in completed if n not in declared]
    if not ordered:
        return ""

    rows = []
    for node in ordered:
        done = node in completed
        rows.append(f"""
            <li class="ha-stage {'ha-stage-done' if done else 'ha-stage-wait'}">
                <span class="ha-stage-mark"></span>
                <span class="ha-stage-name">{escape(_humanize(node))}</span>
                <span class="ha-stage-state">{'Completed' if done else 'Not yet reported'}</span>
            </li>
        """)
    return f"""
        <div class="ha-stages">
            <div class="ha-stages-title">Workflow stages reported by the orchestrator</div>
            <ul>{''.join(rows)}</ul>
        </div>
    """


@st.fragment(run_every=POLL_SECONDS)
def _running_panel(job) -> None:
    """Polls the job inside a fragment so the rest of the page is not re-run.
    When the job finishes, the whole app is re-run to show the result."""
    snap = job.snapshot()
    if snap["status"] not in ("pending", "running"):
        st.rerun(scope="app")
        return

    stages_html = _stage_list(snap)
    no_stage_note = "" if stages_html else (
        '<p class="ha-loading-note">Stage-level status is not reported by the '
        'current workflow configuration. This screen will update when the '
        'workflow returns its result.</p>'
    )
    html(f"""
        <div class="ha-loading-card">
            <div class="ha-loader" role="status" aria-label="Processing">
                <span></span><span></span><span></span>
            </div>
            <h2 class="ha-loading-title">Processing patient information</h2>
            <p class="ha-loading-text">
                The multi-agent workflow is analyzing the submitted information.
                Please keep this page open; the report will appear automatically
                when processing finishes.
            </p>
            <div class="ha-loading-meta">Elapsed time: {int(snap['elapsed'])} s</div>
            {no_stage_note}
            {stages_html}
        </div>
    """)


def render_loading_view(job, on_retry, on_back) -> str:
    """Render the processing screen for `job`.

    Returns the job status. While running, the view re-polls automatically.
    `on_retry` / `on_back` are callbacks wired to the error-state buttons.
    """
    snap = job.snapshot()

    if snap["status"] in ("pending", "running"):
        _running_panel(job)
        return snap["status"]

    if snap["status"] == "failed":
        html(f"""
            <div class="ha-error-card">
                {icon("alert", "ha-error-icon")}
                <div>
                    <h2 class="ha-error-title">The analysis could not be completed</h2>
                    <p>{escape(snap['error'] or 'Unknown error.')}</p>
                </div>
            </div>
        """)
        if snap["error_details"]:
            with st.expander("Technical details"):
                st.code(snap["error_details"], language="text")
        callout(
            "Your form data has been kept. You can retry the analysis or go back "
            "to review the information.", kind="info",
        )
        c1, _, c2 = st.columns([1.2, 2, 1.2])
        with c1:
            st.button("Back to the form", on_click=on_back,
                      use_container_width=True, key="ha_err_back")
        with c2:
            st.button("Retry analysis", type="primary", on_click=on_retry,
                      use_container_width=True, key="ha_err_retry")

    return snap["status"]
