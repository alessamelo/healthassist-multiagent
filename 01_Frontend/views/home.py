"""Home section - landing page introducing HealthAssist."""

import streamlit as st

from components.ui import (disclaimer, footer, html, icon, image,
                           section_title)
from config import HERO_IMAGE
from navigation import get_page

ABOUT_POINTS = [
    ("patient", "Organize patient information",
     "Demographics, symptoms, medical history, medications and laboratory "
     "values are collected through structured forms."),
    ("laboratory", "Analyze laboratory results",
     "Submitted measurements and units are passed to a dedicated laboratory "
     "analysis agent."),
    ("evidence", "Retrieve medical evidence",
     "A retrieval agent searches a local medical knowledge base to ground the "
     "analysis in documented sources."),
    ("safety", "Identify safety concerns",
     "A safety screening agent looks for potential clinical red flags that may "
     "require prompt professional attention."),
    ("report", "Generate preliminary reports",
     "Findings are integrated into a preliminary, evidence-grounded clinical "
     "support report."),
]

WORKFLOW_STEPS = [
    ("patient", "Patient information collection",
     "The user enters demographics, symptoms, history, medications and "
     "laboratory values."),
    ("laboratory", "Laboratory data analysis",
     "Laboratory measurements are reviewed by the laboratory agent."),
    ("evidence", "Medical evidence retrieval",
     "Relevant passages are retrieved from the local knowledge base."),
    ("safety", "Safety screening",
     "Potential red flags in the submitted information are checked."),
    ("integration", "Clinical information integration",
     "Outputs from the specialized agents are combined by the integration agent."),
    ("report", "Report generation",
     "A structured preliminary report is presented, with sources when available."),
]


def render_home() -> None:
    # ---------------- HERO ----------------
    with st.container(key="ha_hero"):
        left, right = st.columns([1.15, 1], gap="large", vertical_alignment="center")
        with left:
            html("""
                <div class="ha-hero-text">
                    <div class="ha-eyebrow">HealthAssist</div>
                    <h1 class="ha-hero-title">Multi-Agent Clinical Support System</h1>
                    <p class="ha-hero-lead">
                        HealthAssist is a locally deployed multi-agent system that
                        organizes patient information, analyzes laboratory results,
                        retrieves relevant medical evidence and screens for safety
                        concerns to produce preliminary clinical support reports.
                    </p>
                </div>
            """)
            b1, b2, _ = st.columns([1.25, 1, 0.4])
            with b1:
                if st.button("Start assessment", type="primary",
                             use_container_width=True, key="home_cta_app"):
                    st.switch_page(get_page("healthassist"))
            with b2:
                if st.button("Watch the demo", use_container_width=True,
                             key="home_cta_demo"):
                    st.switch_page(get_page("demo"))
            html(f"""
                <div class="ha-hero-trust">
                    {icon("local", "ha-trust-icon")}
                    <span>Designed for local execution with locally hosted language models</span>
                </div>
            """)
        with right:
            html(image(HERO_IMAGE, "ha-hero-image",
                       "Illustration of a clinical report connected to specialized agents"))

    # ---------------- ABOUT ----------------
    section_title(
        "About the project",
        "HealthAssist distributes the clinical support task across specialized "
        "agents instead of relying on a single model. It is designed to:",
    )
    cards = "".join(f"""
        <div class="ha-feature">
            <div class="ha-feature-icon-wrap">{icon(ic, "ha-feature-icon")}</div>
            <h3>{title}</h3>
            <p>{text}</p>
        </div>
    """ for ic, title, text in ABOUT_POINTS)
    html(f'<div class="ha-feature-grid">{cards}</div>')

    # ---------------- HOW IT WORKS ----------------
    section_title(
        "How it works",
        "The assessment follows a sequential workflow coordinated by a LangGraph "
        "orchestrator.",
    )
    steps = "".join(f"""
        <li class="ha-flow-step">
            <div class="ha-flow-top">
                <span class="ha-flow-num">{i:02d}</span>
                {icon(ic, "ha-flow-icon")}
            </div>
            <h4>{title}</h4>
            <p>{text}</p>
        </li>
    """ for i, (ic, title, text) in enumerate(WORKFLOW_STEPS, start=1))
    html(f'<ol class="ha-flow">{steps}</ol>')

    # ---------------- DISCLAIMER ----------------
    section_title("Important information")
    disclaimer()
    footer()
