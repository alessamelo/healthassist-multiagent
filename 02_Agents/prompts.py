"""
Central registry of prompt templates (course requirements R1 and R2).

Every LLM call in HealthAssist uses a ChatPromptTemplate defined here, with:
  - a system role describing the task and its limits,
  - input variables,
  - explicit output-format instructions (JSON schema from a LangChain parser).

Prompts:
    SYMPTOM_EXTRACTION_PROMPT   few-shot (4 examples)   Patient Data Agent

Prompts for the next agents are added here as they are implemented.
All examples are synthetic.
"""

from __future__ import annotations

import json

from langchain_core.prompts import (ChatPromptTemplate,
                                    FewShotChatMessagePromptTemplate)

# ---------------------------------------------------------------------------
# SYMPTOM EXTRACTION (Patient Data Agent) - few-shot
# ---------------------------------------------------------------------------
SYMPTOM_EXTRACTION_SYSTEM = """\
You are a clinical data-organization assistant. You extract the symptoms that a \
patient mentions in their own description. You do not diagnose, interpret, or \
suggest causes.

Rules:
1. Include ONLY symptoms explicitly mentioned in the text.
2. source_text: copy the exact words from the text that mention the symptom \
(verbatim, no paraphrasing, no spelling fixes).
3. name: a short label for the symptom, using the patient's wording where possible.
4. body_site, severity, timing: fill only when the words appear in the text; \
otherwise use null.
5. negated: true only when the text says the symptom is absent (e.g. "no fever").
6. If no symptom is mentioned, return an empty list.

Output format:
{format_instructions}
Return only the JSON object, with no extra text."""

# Synthetic examples. Each output satisfies the rules above: every source_text
# and attribute appears verbatim in the example input.
SYMPTOM_EXTRACTION_EXAMPLES = [
    {
        "description": "Sharp pain in my lower back since Monday, worse when bending. "
                       "No numbness in the legs.",
        "output": {"symptoms": [
            {"name": "back pain", "body_site": "lower back", "severity": None,
             "timing": "since Monday", "negated": False,
             "source_text": "Sharp pain in my lower back since Monday"},
            {"name": "numbness", "body_site": "legs", "severity": None, "timing": None,
             "negated": True, "source_text": "No numbness in the legs"},
        ]},
    },
    {
        "description": "My head hurts a lot and I feel dizzy when I stand up.",
        "output": {"symptoms": [
            {"name": "head hurts", "body_site": "head", "severity": "a lot",
             "timing": None, "negated": False, "source_text": "My head hurts a lot"},
            {"name": "dizzy", "body_site": None, "severity": None,
             "timing": "when I stand up", "negated": False,
             "source_text": "I feel dizzy when I stand up"},
        ]},
    },
    {
        "description": "Fever for two days and a dry cough at night, "
                       "no shortness of breath.",
        "output": {"symptoms": [
            {"name": "fever", "body_site": None, "severity": None,
             "timing": "for two days", "negated": False,
             "source_text": "Fever for two days"},
            {"name": "dry cough", "body_site": None, "severity": None,
             "timing": "at night", "negated": False,
             "source_text": "a dry cough at night"},
            {"name": "shortness of breath", "body_site": None, "severity": None,
             "timing": None, "negated": True, "source_text": "no shortness of breath"},
        ]},
    },
    {
        "description": "Routine check-up requested by my employer. I feel fine.",
        "output": {"symptoms": []},
    },
]

_example_prompt = ChatPromptTemplate.from_messages([
    ("human", 'Patient description:\n"""\n{description}\n"""'),
    ("ai", "{output}"),
])

_few_shot = FewShotChatMessagePromptTemplate(
    examples=[{"description": e["description"], "output": json.dumps(e["output"])}
              for e in SYMPTOM_EXTRACTION_EXAMPLES],
    example_prompt=_example_prompt,
)

SYMPTOM_EXTRACTION_PROMPT = ChatPromptTemplate.from_messages([
    ("system", SYMPTOM_EXTRACTION_SYSTEM),
    _few_shot,
    ("human", 'Patient description:\n"""\n{description}\n"""'),
])
