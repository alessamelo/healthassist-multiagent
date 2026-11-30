"""Contact section - project team contact cards."""

from html import escape

from components.ui import footer, html, icon, page_header
from config import CONTACTS


def _initials(name: str) -> str:
    return "".join(part[0] for part in name.split()[:2]).upper()


def render_contact() -> None:
    page_header(
        "Contact",
        "Get in Touch",
        "For questions about the HealthAssist project, contact the project team.",
    )

    cards = "".join(f"""
        <div class="ha-contact-card">
            <div class="ha-contact-avatar">{escape(_initials(c['name']))}</div>
            <h3>{escape(c['name'])}</h3>
            <a class="ha-contact-link" href="mailto:{escape(c['email'], quote=True)}">
                {icon("email", "ha-contact-icon", "Email")}
                <span>{escape(c['email'])}</span>
            </a>
        </div>
    """ for c in CONTACTS)
    html(f'<div class="ha-contact-grid">{cards}</div>')
    footer()
