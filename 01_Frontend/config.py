"""
Central configuration for the HealthAssist frontend.

All paths are resolved relative to this file so the application works when
launched from the repository root with:

    streamlit run 01_Frontend/app.py
"""

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# PATHS
# ---------------------------------------------------------------------------
FRONTEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = FRONTEND_DIR.parent

# Shown in the footer and printed in the terminal, to confirm which code is running.
FRONTEND_VERSION = "2.0 (2026-12-02): report overview, tabs and follow-up chat"

ASSETS_DIR = FRONTEND_DIR / "assets"
ICONS_DIR = ASSETS_DIR / "icons"
STYLES_DIR = FRONTEND_DIR / "styles"

# Navigation logo: a custom assets/logo.png takes precedence over the bundled
# wordmark, so a raster logo can be dropped in without code changes.
NAV_LOGO_CANDIDATES = [ASSETS_DIR / "logo.png", ASSETS_DIR / "logo_wordmark.svg"]
LOGO_ICON = ASSETS_DIR / "logo.svg"
FAVICON = ASSETS_DIR / "favicon.png"
HERO_IMAGE = ASSETS_DIR / "hero.svg"

# Demo video (configurable through an environment variable).
DEMO_VIDEO_PATH = Path(
    os.getenv("HEALTHASSIST_DEMO_VIDEO", str(ASSETS_DIR / "demo.mp4"))
)

# ---------------------------------------------------------------------------
# BACKEND / ORCHESTRATOR INTEGRATION
# ---------------------------------------------------------------------------
# Module that exposes the LangGraph workflow (03_Orchestrator/workflow.py).
WORKFLOW_MODULE = os.getenv(
    "HEALTHASSIST_WORKFLOW_MODULE", "03_Orchestrator.workflow"
)

# Names searched for inside the workflow module, in this order.
#   1. An already-compiled LangGraph graph (anything with .invoke()).
WORKFLOW_GRAPH_NAMES = ["graph", "app", "workflow", "compiled_graph"]
#   2. A factory returning a compiled graph.
WORKFLOW_BUILDER_NAMES = [
    "build_workflow", "build_graph", "create_workflow",
    "get_workflow", "compile_workflow",
]
#   3. A plain function that receives the patient payload and returns a result.
WORKFLOW_FUNCTION_NAMES = ["run_workflow", "run_healthassist", "run"]

# Key under which the patient payload is placed in the initial LangGraph state.
STATE_INPUT_KEY = os.getenv("HEALTHASSIST_STATE_INPUT_KEY", "patient_data")

# ---------------------------------------------------------------------------
# REPORT RENDERING
# ---------------------------------------------------------------------------
# Keys that may wrap the final report inside the returned workflow state.
REPORT_CONTAINER_KEYS = ["final_report", "report", "clinical_report"]

# Report sections and the backend keys that feed each one (first match wins).
# Adjust the aliases once 04_Schemas/report_schema.py is finalized.
# "kind" controls styling:
#   agent    -> AI-generated interpretation
#   evidence -> retrieved evidence / sources
#   safety   -> safety screening (highlighted)
REPORT_SECTIONS = [
    {
        "id": "patient",
        "title": "Patient Information Summary",
        "icon": "patient",
        "kind": "agent",
        "keys": ["patient_summary", "structured_patient_data",
                 "patient_information", "patient_profile"],
    },
    {
        "id": "laboratory",
        "title": "Laboratory Results Analysis",
        "icon": "laboratory",
        "kind": "agent",
        "keys": ["laboratory_analysis", "lab_analysis",
                 "laboratory_findings", "lab_findings",
                 "laboratory_interpretation"],
    },
    {
        "id": "evidence",
        "title": "Medical Evidence and Retrieved Sources",
        "icon": "evidence",
        "kind": "evidence",
        "keys": ["retrieved_evidence", "evidence", "retrieved_documents",
                 "medical_evidence", "sources", "references", "citations"],
    },
    {
        "id": "safety",
        "title": "Safety Screening and Red Flags",
        "icon": "safety",
        "kind": "safety",
        "keys": ["safety_screening", "red_flags", "safety_flags",
                 "safety_assessment", "warnings"],
    },
    {
        "id": "integration",
        "title": "Clinical Integration",
        "icon": "integration",
        "kind": "agent",
        "keys": ["clinical_integration", "integrated_assessment",
                 "integration"],
    },
    {
        "id": "explanations",
        "title": "Preliminary Explanations",
        "icon": "report",
        "kind": "agent",
        "keys": ["preliminary_explanations", "preliminary_explanation",
                 "explanations", "explanation"],
    },
    {
        "id": "recommendations",
        "title": "Recommendations for Professional Evaluation",
        "icon": "recommendation",
        "kind": "agent",
        "keys": ["recommendations", "recommendation",
                 "professional_evaluation", "next_steps"],
    },
]

# Keys never shown in the "additional output" block (inputs / internals).
REPORT_HIDDEN_KEYS = {STATE_INPUT_KEY, "messages", "errors", "error"}

# ---------------------------------------------------------------------------
# CONTACTS (as provided by the project team)
# ---------------------------------------------------------------------------
CONTACTS = [
    {"name": "Daniel Troya", "email": "daniel.troya@gmail.com"},
    {"name": "Alessa Melo", "email": "alessa.melo@gmail.com"},
]
