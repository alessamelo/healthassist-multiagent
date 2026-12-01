"""
Evidence Checker (rule-based, no LLM) - the check of the R7 retry loop.

Checks the report written by the LLM:
  - at least one source was retrieved,
  - every explanation cites at least one source id,
  - every cited id (S1, S2, ...) really exists in the retrieved evidence.

If the check fails, the workflow sends the problems back to the report writer
once (MAX_ATTEMPTS = 2). If it still fails, remove_unsupported() keeps only
the explanations that are backed by a source and marks the rest as
"insufficient evidence".
"""

from __future__ import annotations

import importlib
from typing import List

EvidenceCheck = importlib.import_module("04_Schemas").EvidenceCheck

MAX_ATTEMPTS = 2   # first answer + one retry


def check_report(report, evidence, attempt: int) -> EvidenceCheck:
    ids = {chunk.source_id for chunk in evidence}
    problems: List[str] = []
    if not evidence:
        problems.append("No sources were retrieved for this case.")
    if not report.explanations:
        problems.append("The report has no explanations of the abnormal values.")
    for exp in report.explanations:
        if not exp.source_ids:
            problems.append(f"The explanation of '{exp.finding}' cites no source.")
        unknown = [s for s in exp.source_ids if s not in ids]
        if unknown:
            problems.append(f"The explanation of '{exp.finding}' cites unknown "
                            f"source ids {unknown}; use only {sorted(ids)}.")
    return EvidenceCheck(passed=not problems, problems=problems, attempt=attempt)


def remove_unsupported(report, evidence):
    """Last resort after the retry: drop explanations without valid sources."""
    ids = {chunk.source_id for chunk in evidence}
    supported = [e for e in report.explanations
                 if e.source_ids and all(s in ids for s in e.source_ids)]
    report = report.model_copy(deep=True)
    if len(supported) < len(report.explanations) or not supported:
        report.recommendations.missing_information.append(
            "Insufficient evidence: some findings could not be explained with the "
            "available sources.")
    report.explanations = supported
    return report
