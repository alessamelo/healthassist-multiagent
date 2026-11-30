import base64
from pathlib import Path

import streamlit as st

# ─────────────────────────────────────────────────────────────
# ASSETS
# Put your files in an "assets" folder next to this script:
#   assets/logo.png          → header + sidebar logo
#   assets/hero.png          → hero image (right side of banner)
#   assets/lab.png           → Laboratory Interpretation card
#   assets/triage.png        → Urgency Triage card
#   assets/privacy.png       → Privacy section
# Any missing image is simply skipped (an icon is shown instead).
# ─────────────────────────────────────────────────────────────
ASSETS_DIR = Path(__file__).parent / "assets"

LOGO_PATH = ASSETS_DIR / "logo.png"
HERO_IMAGE = ASSETS_DIR / "hero.png"
LAB_IMAGE = ASSETS_DIR / "lab.png"
TRIAGE_IMAGE = ASSETS_DIR / "triage.png"
PRIVACY_IMAGE = ASSETS_DIR / "privacy.png"


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────
def _img_b64(path: Path) -> str | None:
    """Return a data URI for an image, or None if it doesn't exist."""
    if not path.exists():
        return None
    mime = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".svg": "image/svg+xml",
        ".webp": "image/webp",
    }.get(path.suffix.lower(), "image/png")
    data = base64.b64encode(path.read_bytes()).decode()
    return f"data:{mime};base64,{data}"


def _html(content: str):
    """Render HTML. Strips indentation so Markdown doesn't treat it as code."""
    cleaned = "\n".join(line.strip() for line in content.splitlines())
    st.markdown(cleaned, unsafe_allow_html=True)


def _image_or_icon(path: Path, icon: str, css_class: str) -> str:
    src = _img_b64(path)
    if src:
        return f'<img src="{src}" class="{css_class}" alt="">'
    return f'<div class="{css_class} icon-fallback">{icon}</div>'


# ─────────────────────────────────────────────────────────────
# STYLES
# ─────────────────────────────────────────────────────────────
def _inject_css():
    st.markdown(
        """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --primary: #0B5394;
    --primary-dark: #073763;
    --accent: #1AA6A6;
    --accent-soft: #E6F6F6;
    --bg: #F4F8FB;
    --card: #FFFFFF;
    --text: #1F2D3D;
    --muted: #5B6B7C;
    --border: #E1E8EF;
    --warning-bg: #FFF8E6;
    --warning-border: #F2B544;
}

html, body, [class*="css"], .stMarkdown, .stApp {
    font-family: 'Inter', sans-serif;
    color: var(--text);
}
.stApp { background: var(--bg); }
.block-container { padding-top: 3.5rem; max-width: 1150px; }

/* ---------- Top bar ---------- */
.topbar {
    display: flex; align-items: center; justify-content: space-between;
    background: var(--card); border: 1px solid var(--border);
    border-radius: 14px; padding: 0.8rem 1.4rem; margin-bottom: 1.4rem;
    box-shadow: 0 2px 8px rgba(11, 83, 148, 0.05);
}
.topbar-brand { display: flex; align-items: center; gap: 0.8rem; }
.topbar-logo { height: 44px; width: auto; object-fit: contain; }
.topbar-logo.icon-fallback {
    width: 44px; height: 44px; border-radius: 10px;
    background: var(--primary); color: #fff; font-size: 1.4rem;
    display: flex; align-items: center; justify-content: center;
}
.topbar-name { font-size: 1.25rem; font-weight: 700; color: var(--primary-dark); }
.topbar-tag {
    font-size: 0.78rem; font-weight: 600; color: var(--accent);
    background: var(--accent-soft); padding: 0.3rem 0.75rem; border-radius: 999px;
}

/* ---------- Hero ---------- */
.hero {
    display: flex; align-items: center; gap: 2rem;
    background: linear-gradient(135deg, var(--primary) 0%, var(--primary-dark) 100%);
    color: #fff; border-radius: 20px; padding: 2.6rem 2.8rem;
    box-shadow: 0 10px 30px rgba(7, 55, 99, 0.25);
    position: relative; overflow: hidden;
}
.hero::after {
    content: ""; position: absolute; right: -80px; top: -80px;
    width: 280px; height: 280px; border-radius: 50%;
    background: rgba(255,255,255,0.06);
}
.hero-text { flex: 1.3; z-index: 1; }
.hero-eyebrow {
    display: inline-block; font-size: 0.8rem; font-weight: 600;
    letter-spacing: 0.08em; text-transform: uppercase;
    background: rgba(255,255,255,0.15); padding: 0.35rem 0.8rem;
    border-radius: 999px; margin-bottom: 1rem;
}
.hero h1 {
    color: #fff !important; font-size: 2.6rem; font-weight: 700;
    margin: 0 0 0.4rem 0; padding: 0;
}
.hero h3 {
    color: #CFE3F5 !important; font-weight: 500; font-size: 1.15rem;
    margin: 0 0 1rem 0; padding: 0;
}
.hero p { color: #E8F1FA; font-size: 1rem; line-height: 1.65; margin: 0; }
.hero-media { flex: 1; z-index: 1; text-align: center; }
.hero-img {
    width: 100%; max-height: 260px; object-fit: cover;
    border-radius: 16px; border: 4px solid rgba(255,255,255,0.18);
}
.hero-img.icon-fallback {
    font-size: 6rem; border: none; background: rgba(255,255,255,0.08);
    padding: 2rem; border-radius: 20px;
}

/* ---------- Trust badges ---------- */
.badges { display: flex; gap: 0.8rem; flex-wrap: wrap; margin: 1.2rem 0 0.4rem 0; }
.badge {
    flex: 1; min-width: 180px; background: var(--card);
    border: 1px solid var(--border); border-radius: 12px;
    padding: 0.85rem 1rem; display: flex; align-items: center; gap: 0.7rem;
    font-size: 0.9rem; font-weight: 600; color: var(--primary-dark);
}
.badge span { font-size: 1.3rem; }

/* ---------- Section headers ---------- */
.section-title {
    font-size: 1.55rem; font-weight: 700; color: var(--primary-dark);
    margin: 2.4rem 0 0.3rem 0; display: flex; align-items: center; gap: 0.6rem;
}
.section-title::before {
    content: ""; width: 6px; height: 26px; border-radius: 4px;
    background: var(--accent); display: inline-block;
}
.section-sub { color: var(--muted); font-size: 1rem; line-height: 1.65; margin-bottom: 1.1rem; }

/* ---------- Cards ---------- */
.card {
    background: var(--card); border: 1px solid var(--border);
    border-radius: 16px; padding: 1.5rem; height: 100%;
    box-shadow: 0 4px 14px rgba(11, 83, 148, 0.05);
    transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.card:hover { transform: translateY(-3px); box-shadow: 0 10px 24px rgba(11, 83, 148, 0.10); }
.card-img { width: 100%; height: 170px; object-fit: cover; border-radius: 12px; margin-bottom: 1rem; }
.card-img.icon-fallback {
    height: auto; width: 56px; font-size: 1.8rem; padding: 0.6rem;
    background: var(--accent-soft); text-align: center; border-radius: 12px;
}
.card h4 { color: var(--primary-dark); font-size: 1.2rem; font-weight: 700; margin: 0 0 0.7rem 0; }
.card ul { padding-left: 0; margin: 0; list-style: none; }
.card li {
    padding: 0.4rem 0 0.4rem 1.7rem; position: relative;
    color: var(--text); font-size: 0.96rem; border-bottom: 1px dashed var(--border);
}
.card li:last-child { border-bottom: none; }
.card li::before {
    content: "✓"; position: absolute; left: 0; top: 0.4rem;
    color: var(--accent); font-weight: 700;
}

/* ---------- Scope ---------- */
.scope-card { display: flex; gap: 1rem; align-items: flex-start; }
.scope-icon {
    font-size: 1.7rem; background: var(--accent-soft); border-radius: 12px;
    padding: 0.6rem 0.75rem; line-height: 1;
}
.scope-card p { margin: 0.2rem 0 0 0; color: var(--muted); font-size: 0.95rem; }
.note {
    margin-top: 1rem; background: var(--accent-soft); border-left: 4px solid var(--accent);
    padding: 0.9rem 1.1rem; border-radius: 8px; color: var(--primary-dark); font-size: 0.95rem;
}

/* ---------- Workflow ---------- */
.step {
    background: var(--card); border: 1px solid var(--border); border-radius: 14px;
    padding: 1.2rem 1rem; text-align: center; height: 100%;
    box-shadow: 0 4px 14px rgba(11, 83, 148, 0.05); position: relative;
}
.step-num {
    width: 42px; height: 42px; border-radius: 50%; margin: 0 auto 0.7rem auto;
    background: linear-gradient(135deg, var(--accent), var(--primary));
    color: #fff; font-weight: 700; display: flex; align-items: center; justify-content: center;
}
.step h5 { color: var(--primary-dark); font-size: 0.98rem; font-weight: 700; margin: 0 0 0.4rem 0; }
.step p { color: var(--muted); font-size: 0.86rem; line-height: 1.5; margin: 0; }

/* ---------- Privacy ---------- */
.privacy {
    display: flex; gap: 1.8rem; align-items: center;
    background: var(--card); border: 1px solid var(--border);
    border-radius: 18px; padding: 1.8rem;
    box-shadow: 0 4px 14px rgba(11, 83, 148, 0.05);
}
.privacy-img { width: 260px; max-width: 40%; border-radius: 14px; object-fit: cover; }
.privacy-img.icon-fallback {
    width: 110px; font-size: 3.4rem; text-align: center; padding: 1.2rem;
    background: var(--accent-soft);
}
.privacy p { color: var(--text); line-height: 1.65; margin: 0 0 0.7rem 0; }
.privacy .small { color: var(--muted); font-size: 0.88rem; margin: 0; }

/* ---------- Disclaimer ---------- */
.disclaimer {
    background: var(--warning-bg); border: 1px solid var(--warning-border);
    border-left: 6px solid var(--warning-border); border-radius: 14px;
    padding: 1.4rem 1.6rem;
}
.disclaimer h4 { margin: 0 0 0.6rem 0; color: #8A5A00; font-size: 1.1rem; }
.disclaimer p { margin: 0 0 0.6rem 0; color: #5C4400; line-height: 1.6; font-size: 0.95rem; }
.disclaimer p:last-child { margin-bottom: 0; }

/* ---------- Footer ---------- */
.footer {
    margin-top: 2.6rem; padding: 1.2rem; text-align: center;
    color: var(--muted); font-size: 0.85rem; border-top: 1px solid var(--border);
}

/* ---------- Responsive ---------- */
@media (max-width: 800px) {
    .hero, .privacy { flex-direction: column; text-align: left; }
    .hero h1 { font-size: 2rem; }
    .privacy-img { max-width: 100%; width: 100%; }
}
</style>
""",
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────
# PAGE
# ─────────────────────────────────────────────────────────────
def render_home():
    _inject_css()

    # Sidebar / app logo (Streamlit >= 1.35)
    if LOGO_PATH.exists() and hasattr(st, "logo"):
        st.logo(str(LOGO_PATH))

    # ---------- TOP BAR ----------
    logo_html = _image_or_icon(LOGO_PATH, "✚", "topbar-logo")
    _html(f"""
        <div class="topbar">
            <div class="topbar-brand">
                {logo_html}
                <div class="topbar-name">HealthAssist</div>
            </div>
            <div class="topbar-tag">Academic Prototype · Local Deployment</div>
        </div>
    """)

    # ---------- HERO ----------
    hero_media = _image_or_icon(HERO_IMAGE, "🩺", "hero-img")
    _html(f"""
        <div class="hero">
            <div class="hero-text">
                <div class="hero-eyebrow">Clinical Decision Support</div>
                <h1>HealthAssist</h1>
                <h3>Multi-Agent System for Laboratory Interpretation and Urgency Triage</h3>
                <p>
                    A locally deployed multi-agent system designed to organize clinical
                    information, interpret laboratory results, and identify potential
                    warning signs requiring medical attention — generating structured,
                    evidence-supported preliminary assessments.
                </p>
            </div>
            <div class="hero-media">{hero_media}</div>
        </div>
    """)

    # ---------- TRUST BADGES ----------
    _html("""
        <div class="badges">
            <div class="badge"><span>🔒</span> Local &amp; private processing</div>
            <div class="badge"><span>📚</span> Evidence-supported outputs</div>
            <div class="badge"><span>🧠</span> Specialized AI agents</div>
            <div class="badge"><span>⚕️</span> Safety screening built in</div>
        </div>
    """)

    # ---------- ABOUT ----------
    _html("""
        <div class="section-title">About the Platform</div>
        <div class="section-sub">
            Rather than relying on a single model, HealthAssist distributes tasks across
            specialized components responsible for information extraction, laboratory
            interpretation, medical evidence retrieval, safety screening, and clinical
            report validation.
        </div>
    """)

    # ---------- CAPABILITIES ----------
    _html('<div class="section-title">What can HealthAssist do?</div>')

    col1, col2 = st.columns(2, gap="large")
    with col1:
        img = _image_or_icon(LAB_IMAGE, "🧪", "card-img")
        _html(f"""
            <div class="card">
                {img}
                <h4>Laboratory Interpretation</h4>
                <ul>
                    <li>Organize laboratory measurements</li>
                    <li>Validate measurement units</li>
                    <li>Compare results against reference ranges</li>
                    <li>Identify abnormal laboratory findings</li>
                </ul>
            </div>
        """)
    with col2:
        img = _image_or_icon(TRIAGE_IMAGE, "🚑", "card-img")
        _html(f"""
            <div class="card">
                {img}
                <h4>Urgency Triage</h4>
                <ul>
                    <li>Identify predefined clinical warning signs</li>
                    <li>Evaluate potential urgency</li>
                    <li>Retrieve supporting medical evidence</li>
                    <li>Recommend an appropriate level of medical evaluation</li>
                </ul>
            </div>
        """)

    # ---------- CLINICAL SCOPE ----------
    _html("""
        <div class="section-title">Clinical Scope</div>
        <div class="section-sub">The initial implementation focuses on two clinical systems.</div>
    """)

    s1, s2 = st.columns(2, gap="large")
    with s1:
        _html("""
            <div class="card scope-card">
                <div class="scope-icon">🫘</div>
                <div>
                    <h4>Renal System</h4>
                    <p>Laboratory measurements associated with kidney function.</p>
                </div>
            </div>
        """)
    with s2:
        _html("""
            <div class="card scope-card">
                <div class="scope-icon">🩸</div>
                <div>
                    <h4>Hepatic System</h4>
                    <p>Laboratory measurements associated with liver function.</p>
                </div>
            </div>
        """)

    _html("""
        <div class="note">
            ℹ️ The system focuses on laboratory interpretation and urgency assessment
            rather than autonomous disease diagnosis.
        </div>
    """)

    # ---------- WORKFLOW ----------
    _html("""
        <div class="section-title">How does it work?</div>
        <div class="section-sub">HealthAssist follows a five-stage multi-agent workflow.</div>
    """)

    steps = [
        ("Information Extraction",
         "Organizes patient information, symptoms, history, and lab results."),
        ("Laboratory Interpretation",
         "Evaluates measurements using structured reference information."),
        ("Knowledge Retrieval",
         "Retrieves relevant information from medical knowledge sources."),
        ("Safety Screening",
         "Checks predefined warning signs and critical findings."),
        ("Clinical Integration",
         "Combines findings, validates evidence, and generates the report."),
    ]
    cols = st.columns(len(steps), gap="small")
    for i, (col, (title, desc)) in enumerate(zip(cols, steps), start=1):
        with col:
            _html(f"""
                <div class="step">
                    <div class="step-num">{i}</div>
                    <h5>{title}</h5>
                    <p>{desc}</p>
                </div>
            """)

    # ---------- PRIVACY ----------
    _html('<div class="section-title">Privacy and Data Security</div>')
    privacy_img = _image_or_icon(PRIVACY_IMAGE, "🛡️", "privacy-img")
    _html(f"""
        <div class="privacy">
            {privacy_img}
            <div>
                <p>
                    HealthAssist is designed to operate locally, using locally deployed
                    language models and locally stored knowledge resources. This
                    architecture aims to reduce the exposure of submitted clinical
                    information to external services.
                </p>
                <p>
                    Patient information is processed within the local application
                    environment, without requiring paid external AI APIs for language
                    model inference.
                </p>
                <p class="small">
                    <b>Local execution:</b> privacy properties depend on the actual
                    configuration of the application, storage, network access, and
                    connected services.
                </p>
            </div>
        </div>
    """)

    # ---------- DISCLAIMER ----------
    _html("""
        <div class="section-title">Important Considerations</div>
        <div class="disclaimer">
            <h4>⚠️ Academic decision-support prototype</h4>
            <p>
                HealthAssist does not provide medical diagnoses, prescribe treatments,
                or replace healthcare professionals.
            </p>
            <p>
                Its outputs are preliminary interpretations based on available information
                and supporting medical sources. Insufficient or incomplete information may
                limit the reliability of its results.
            </p>
            <p>
                <b>In case of potentially urgent symptoms or warning signs, seek
                professional medical evaluation</b> rather than relying on this application.
            </p>
        </div>
    """)

    # ---------- FOOTER ----------
    _html("""
        <div class="footer">
            HealthAssist · Academic Multi-Agent AI Project
        </div>
    """)


if __name__ == "__main__":
    st.set_page_config(page_title="HealthAssist", page_icon="🩺", layout="wide")
    render_home()
