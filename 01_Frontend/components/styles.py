import streamlit as st

from config import STYLES_DIR


def load_css() -> None:
    """Inject the centralized stylesheet (styles/main.css)."""
    css_path = STYLES_DIR / "main.css"
    css = css_path.read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
