"""
Safety Screener (rule-based, no LLM).

Looks for warning symptoms in the patient's own text. The list of terms is in
06_Knowledge_Base/lab_reference.json -> symptom_red_flags.

A simple negation rule avoids false alarms: "no chest pain" or
"without confusion" are NOT red flags.

It runs as one branch of the laboratory agent's RunnableParallel (R4).
Critical lab values are added to the red flags later, in combine_results().
"""

from __future__ import annotations

import importlib
import re
from typing import List

load_rules = importlib.import_module("05_Services.laboratory_service").load_rules

# "no", "not", "without", "denies" followed by up to two words and then the term.
NEGATION = r"\b(?:no|not|without|denies)\s+(?:\w+\s+){{0,2}}{term}"


def is_negated(term: str, text: str) -> bool:
    return re.search(NEGATION.format(term=re.escape(term)), text) is not None


def screen_symptoms(text: str) -> List[str]:
    """Return the warning symptoms mentioned (and not negated) in `text`."""
    text = (text or "").lower()
    flags = []
    for term in load_rules()["symptom_red_flags"]["terms"]:
        if re.search(rf"\b{re.escape(term)}\b", text) and not is_negated(term, text):
            flags.append(f"Warning symptom reported: {term}")
    return flags
