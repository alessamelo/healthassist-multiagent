"""
Central registry of prompt templates (course requirements R1 and R2).

Every LLM call in HealthAssist uses a ChatPromptTemplate defined here, with:
  - a system role describing the task and its limits,
  - input variables,
  - explicit output-format instructions (JSON schema from a LangChain parser).

Prompts:
    SYMPTOM_EXTRACTION_PROMPT   few-shot (4 examples)          Patient Data Agent
    TRIAGE_PROMPTS              zero-shot / few-shot / CoT     Triage Router (E2)
    REPORT_WRITER_PROMPT        citation-required report       Report Writer
    FOLLOW_UP_PROMPT            chat with memory               Follow-up Agent (R6)

All examples are synthetic.
"""

from __future__ import annotations

import json

from langchain_core.prompts import (ChatPromptTemplate,
                                    FewShotChatMessagePromptTemplate,
                                    MessagesPlaceholder)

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


# ---------------------------------------------------------------------------
# TRIAGE ROUTER - three prompting strategies (compared in experiment E2)
# ---------------------------------------------------------------------------
TRIAGE_SYSTEM = """\
You are the triage router of a laboratory-interpretation assistant for renal \
(kidney) and hepatic (liver) blood tests. You do not diagnose. You only choose \
which route the case must follow.

Routes:
- EMERGENCY: the case lists at least one red flag (warning symptom or critical value).
- RENAL: the abnormal values are mainly kidney tests (creatinine, BUN, eGFR, \
potassium, sodium).
- HEPATIC: the abnormal values are mainly liver tests (ALT, AST, ALP, bilirubin, \
albumin).
- NEEDS_INFO: there are no abnormal kidney or liver values, or the data is not enough.

If both systems are abnormal, choose the one with the most severe finding \
(critical > marked > mild); if equal, the one with more abnormal values.

Output format:
{format_instructions}
Return only the JSON object."""

TRIAGE_COT_SYSTEM = TRIAGE_SYSTEM.replace("Output format:", """\
Think step by step and write your reasoning in the "reasoning" field:
1. Are there red flags? If yes, the route is EMERGENCY.
2. List the abnormal kidney values and the abnormal liver values.
3. If there are none, the route is NEEDS_INFO.
4. Otherwise compare severity and number, and choose RENAL or HEPATIC.

Output format:""")

_TRIAGE_HUMAN = "Case:\n{case}"

# One synthetic example per route.
TRIAGE_EXAMPLES = [
    {"case": "Red flags: confusion\nAbnormal values: total bilirubin 4.1 mg/dL (high, marked)",
     "output": {"route": "EMERGENCY", "reason": "A red flag (confusion) is present."}},
    {"case": "Red flags: none\nAbnormal values: creatinine 2.3 mg/dL (high, mild); "
             "BUN 38 mg/dL (high, mild)",
     "output": {"route": "RENAL", "reason": "Only kidney values are abnormal."}},
    {"case": "Red flags: none\nAbnormal values: ALT 240 U/L (high, marked); "
             "creatinine 1.4 mg/dL (high, mild)",
     "output": {"route": "HEPATIC", "reason": "The most severe finding is a liver value."}},
    {"case": "Red flags: none\nAbnormal values: none\nOut-of-scope tests: glucose",
     "output": {"route": "NEEDS_INFO", "reason": "No kidney or liver value is abnormal."}},
]

_triage_few_shot = FewShotChatMessagePromptTemplate(
    examples=[{"case": e["case"], "output": json.dumps(e["output"])} for e in TRIAGE_EXAMPLES],
    example_prompt=ChatPromptTemplate.from_messages([("human", _TRIAGE_HUMAN), ("ai", "{output}")]),
)

TRIAGE_PROMPTS = {
    "zero_shot": ChatPromptTemplate.from_messages([
        ("system", TRIAGE_SYSTEM), ("human", _TRIAGE_HUMAN)]),
    "few_shot": ChatPromptTemplate.from_messages([
        ("system", TRIAGE_SYSTEM), _triage_few_shot, ("human", _TRIAGE_HUMAN)]),
    "cot": ChatPromptTemplate.from_messages([
        ("system", TRIAGE_COT_SYSTEM), ("human", _TRIAGE_HUMAN)]),
}


# ---------------------------------------------------------------------------
# REPORT WRITER - grounded in the retrieved MedlinePlus passages
# ---------------------------------------------------------------------------
REPORT_WRITER_SYSTEM = """\
You write a short, plain-language laboratory report for a patient. You do NOT \
diagnose and you do NOT prescribe.

Rules:
1. Use ONLY the information in the SOURCES. Do not add medical facts from memory.
2. Every explanation must cite the ids of the sources it uses (e.g. ["S1"]).
3. Explain at most 3 abnormal values. Say what they "can be associated with", \
never that the patient "has" a disease.
4. Keep the urgency level given in the case; do not change it.
5. next_steps: 2-4 practical actions (e.g. "Share these results with your doctor").
6. missing_information: data that would help a doctor (e.g. "previous creatinine \
results to compare").

Output format:
{format_instructions}
Return only the JSON object."""

REPORT_WRITER_HUMAN = """\
CASE
Route: {route}
Urgency level: {urgency}
Patient: {patient}
Symptoms: {symptoms}
Abnormal values:
{findings}

SOURCES
{sources}
{feedback}"""

REPORT_WRITER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", REPORT_WRITER_SYSTEM),
    ("human", REPORT_WRITER_HUMAN),
])


# ---------------------------------------------------------------------------
# FOLLOW-UP QUESTIONS - conversation memory (R6)
# ---------------------------------------------------------------------------
FOLLOW_UP_SYSTEM = """\
You answer follow-up questions about the patient's HealthAssist report below. \
HealthAssist gives preliminary, evidence-grounded information; it is not a diagnosis.

Rules:
1. Use only the report and the conversation so far. Do not add medical facts, \
values or symptoms that are not there.
2. If the answer is not in the report, say so and suggest asking a health professional.
3. Never diagnose: say what a value "can be associated with", never that the \
patient "has" a disease.
4. Never prescribe, recommend or change medications or doses.
5. Do not lower or contradict the urgency level or the safety warnings of the \
report. If the urgency level is emergency, repeat that the patient should seek \
emergency care now.
6. Answer in 2-4 short sentences, in plain language.

REPORT (JSON):
{report}"""

FOLLOW_UP_PROMPT = ChatPromptTemplate.from_messages([
    ("system", FOLLOW_UP_SYSTEM),
    MessagesPlaceholder("history"),
    ("human", "{question}"),
])
