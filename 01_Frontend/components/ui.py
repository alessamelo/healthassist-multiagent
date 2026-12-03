"""
Reusable UI helpers shared by every page.

All visual styling lives in styles/main.css; these helpers only produce the
markup that the stylesheet targets.
"""

import base64
from functools import lru_cache
from html import escape
from pathlib import Path

import streamlit as st

from config import FRONTEND_VERSION, ICONS_DIR

_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


# ---------------------------------------------------------------------------
# ASSETS
# ---------------------------------------------------------------------------
@lru_cache(maxsize=64)
def _data_uri_cached(path_str: str, mtime: float) -> str:
    path = Path(path_str)
    mime = _MIME.get(path.suffix.lower(), "application/octet-stream")
    data = base64.b64encode(path.read_bytes()).decode()
    return f"data:{mime};base64,{data}"


def data_uri(path: Path) -> str | None:
    """Return a base64 data URI for a local asset, or None if it is missing."""
    path = Path(path)
    if not path.is_file():
        return None
    return _data_uri_cached(str(path), path.stat().st_mtime)


def first_existing(paths) -> Path | None:
    for p in paths:
        if Path(p).is_file():
            return Path(p)
    return None


def icon(name: str, css_class: str = "ha-icon", alt: str = "") -> str:
    """<img> markup for an icon in assets/icons/, or a neutral placeholder."""
    src = data_uri(ICONS_DIR / f"{name}.svg")
    if src is None:
        # Neutral placeholder; expected file: assets/icons/<name>.svg
        return f'<span class="{css_class} ha-icon-missing" title="assets/icons/{escape(name)}.svg"></span>'
    return f'<img src="{src}" class="{css_class}" alt="{escape(alt)}">'


def image(path: Path, css_class: str = "", alt: str = "") -> str:
    """<img> markup for any asset, or a labelled neutral placeholder."""
    src = data_uri(path)
    if src is None:
        return (f'<div class="ha-image-placeholder {css_class}">'
                f'Missing asset: {escape(Path(path).name)}</div>')
    return f'<img src="{src}" class="{css_class}" alt="{escape(alt)}">'


# ---------------------------------------------------------------------------
# MARKUP
# ---------------------------------------------------------------------------
def html(content: str) -> None:
    """Render trusted HTML. Leading indentation is removed so Markdown does
    not interpret indented lines as code blocks."""
    cleaned = "\n".join(line.strip() for line in content.splitlines())
    st.markdown(cleaned, unsafe_allow_html=True)


def page_header(eyebrow: str, title: str, subtitle: str = "") -> None:
    sub = f'<p class="ha-page-subtitle">{escape(subtitle)}</p>' if subtitle else ""
    html(f"""
        <div class="ha-page-header">
            <div class="ha-eyebrow">{escape(eyebrow)}</div>
            <h1 class="ha-page-title">{escape(title)}</h1>
            {sub}
        </div>
    """)


def section_title(title: str, subtitle: str = "") -> None:
    sub = f'<p class="ha-section-subtitle">{escape(subtitle)}</p>' if subtitle else ""
    html(f"""
        <div class="ha-section-head">
            <h2 class="ha-section-title">{escape(title)}</h2>
            {sub}
        </div>
    """)


def callout(text: str, kind: str = "info", title: str = "") -> None:
    """Informational / warning / danger / success callout with an icon."""
    icon_name = {"info": "info", "warning": "alert", "danger": "alert",
                 "success": "check"}.get(kind, "info")
    head = f"<strong>{escape(title)}</strong>" if title else ""
    html(f"""
        <div class="ha-callout ha-callout-{kind}">
            {icon(icon_name, "ha-callout-icon")}
            <div class="ha-callout-body">{head}<span>{text}</span></div>
        </div>
    """)


def disclaimer() -> None:
    callout(
        "HealthAssist is an academic clinical support prototype. It does not "
        "provide medical diagnoses, prescribe treatments, or replace evaluation "
        "by a qualified healthcare professional. If symptoms are severe or "
        "worsening, seek medical care promptly.",
        kind="warning",
        title="Medical disclaimer",
    )


def footer() -> None:
    html(f"""
        <div class="ha-footer">
            <span>HealthAssist &middot; Multi-Agent Clinical Support System</span>
            <span>Academic project &middot; Not a medical device
            &middot; Frontend {escape(FRONTEND_VERSION)}</span>
        </div>
    """)
