"""
HealthAssist - Multi-Agent Clinical Support System (Streamlit frontend).

Run from the repository root:
    streamlit run 01_Frontend/app.py
"""

import sys
from pathlib import Path

# Make the frontend modules importable regardless of the working directory.
FRONTEND_DIR = Path(__file__).resolve().parent
if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))

import streamlit as st  # noqa: E402

import config  # noqa: E402
from components.styles import load_css  # noqa: E402
from components.ui import first_existing  # noqa: E402
from navigation import PAGES  # noqa: E402
from views.contact import render_contact  # noqa: E402
from views.demo import render_demo  # noqa: E402
from views.healthassist import render_healthassist  # noqa: E402
from views.home import render_home  # noqa: E402

st.set_page_config(
    page_title="HealthAssist",
    page_icon=str(config.FAVICON) if config.FAVICON.is_file() else None,
    layout="wide",
    initial_sidebar_state="collapsed",
)

load_css()


@st.cache_resource(show_spinner=False)
def _announce_version() -> None:
    """Print once which code this server runs (helps when an old copy is still open)."""
    print(f"HealthAssist frontend {config.FRONTEND_VERSION}\n  running from: {FRONTEND_DIR}",
          flush=True)


_announce_version()

nav_logo = first_existing(config.NAV_LOGO_CANDIDATES)
if nav_logo is not None:
    st.logo(str(nav_logo), size="large")

PAGES.update({
    "home": st.Page(render_home, title="Home", url_path="home", default=True),
    "healthassist": st.Page(render_healthassist, title="HealthAssist",
                            url_path="healthassist"),
    "demo": st.Page(render_demo, title="Demo", url_path="demo"),
    "contact": st.Page(render_contact, title="Contact", url_path="contact"),
})

current = st.navigation(list(PAGES.values()), position="top")
current.run()
