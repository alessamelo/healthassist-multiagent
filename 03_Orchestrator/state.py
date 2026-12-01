"""Typed shared state of the HealthAssist LangGraph workflow (R7).

Every node reads what it needs from this dictionary and returns only the keys
it changes; LangGraph merges them into the state.
"""

from __future__ import annotations

import importlib
from typing import Any, Dict, List, Optional, TypedDict

_schemas = importlib.import_module("04_Schemas")

# Key under which the frontend places its payload in the initial state
# (01_Frontend/config.py -> STATE_INPUT_KEY).
INPUT_KEY = "patient_data"


class HealthAssistState(TypedDict, total=False):
    # Input: raw payload from the frontend (patient + laboratory forms).
    patient_data: Dict[str, Any]
    # 1. input_validator
    validation: Optional[_schemas.ValidationReport]
    # 2. patient_data_agent
    patient_summary: Optional[_schemas.PatientSummary]
    # 3. laboratory_agent (parallel branches)
    laboratory_analysis: _schemas.LaboratoryAnalysis
    safety_screening: _schemas.SafetyScreening
    # 4. triage_router
    triage: _schemas.TriageResult
    # 5. renal_retrieval / hepatic_retrieval
    retrieved_evidence: List[_schemas.EvidenceChunk]
    # 6. report_writer / emergency_report / needs_info_report
    final_report: _schemas.ClinicalReport
    # 7. evidence_checker (retry loop)
    report_attempts: int
    evidence_check: _schemas.EvidenceCheck
    # Set only when a node fails unexpectedly.
    error: Optional[_schemas.WorkflowError]
    # Set only when the workflow stops early (validation failed or error);
    # the frontend then shows the validation screen instead of the report.
    response: _schemas.WorkflowResponse
