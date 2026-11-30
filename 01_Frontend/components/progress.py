"""Visible progress indicator for the HealthAssist guided workflow."""

from components.ui import html

STEPS = [
    ("patient", "Patient information"),
    ("laboratory", "Laboratory results"),
    ("review", "Review"),
    ("processing", "Processing"),
    ("report", "Results"),
]


def render_progress(current: str) -> None:
    keys = [k for k, _ in STEPS]
    current_index = keys.index(current) if current in keys else 0

    items = []
    for i, (_, label) in enumerate(STEPS):
        if i < current_index:
            state = "done"
        elif i == current_index:
            state = "active"
        else:
            state = "todo"
        items.append(f"""
            <li class="ha-step ha-step-{state}">
                <span class="ha-step-dot">{i + 1}</span>
                <span class="ha-step-label">{label}</span>
            </li>
        """)

    html(f"""
        <nav class="ha-progress" aria-label="Assessment progress">
            <ol>{''.join(items)}</ol>
            <div class="ha-progress-mobile">Step {current_index + 1} of {len(STEPS)}:
                {STEPS[current_index][1]}</div>
        </nav>
    """)
