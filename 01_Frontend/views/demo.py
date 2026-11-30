"""Demo section - embedded demonstration video."""

import streamlit as st

from components.ui import footer, html, icon, page_header
from config import DEMO_VIDEO_PATH, FRONTEND_DIR


def _display_path() -> str:
    try:
        return str(DEMO_VIDEO_PATH.relative_to(FRONTEND_DIR.parent)).replace("\\", "/")
    except ValueError:
        return str(DEMO_VIDEO_PATH)


def render_demo() -> None:
    page_header(
        "Demo",
        "HealthAssist Demonstration",
        "A walkthrough of the complete assessment flow: entering patient "
        "information and laboratory results, running the multi-agent workflow, "
        "and reviewing the generated clinical support report.",
    )

    with st.container(key="ha_video_frame"):
        if DEMO_VIDEO_PATH.is_file():
            st.video(str(DEMO_VIDEO_PATH))
        else:
            html(f"""
                <div class="ha-video-placeholder">
                    {icon("video", "ha-video-placeholder-icon")}
                    <h3>Demonstration video not available yet</h3>
                    <p>Add the video file at</p>
                    <code>{_display_path()}</code>
                    <p class="ha-muted">It will be displayed here automatically,
                    with standard playback controls.</p>
                </div>
            """)

    html("""
        <div class="ha-demo-notes">
            <div class="ha-demo-note">
                <h4>What the demonstration covers</h4>
                <p>Navigation through the platform, completion of the patient and
                laboratory forms, the processing stage, and the structure of the
                final report.</p>
            </div>
            <div class="ha-demo-note">
                <h4>Interpreting the output</h4>
                <p>Reports are preliminary and intended to support, not replace,
                evaluation by qualified healthcare professionals.</p>
            </div>
        </div>
    """)
    footer()
