"""
Laboratory Agent (no LLM: lab values are interpreted only by deterministic tools).

Runs four branches at the same time with RunnableParallel (R4) and combines them:

    renal      -> check_reference_range for kidney tests (+ calculate_egfr tool)
    hepatic    -> check_reference_range for liver tests
    red_flags  -> safety_screener.screen_symptoms on the patient's text
    out_of_scope -> tests that are not renal or hepatic

    combine_results -> LaboratoryAnalysis (findings) + SafetyScreening (urgency)

Urgency rules:
    emergency  any red flag (warning symptom or critical value)
    prompt     any value far outside its range ("marked")
    routine    otherwise
"""

from __future__ import annotations

import importlib
from typing import Any, Dict, List, Tuple

from langchain_core.runnables import RunnableLambda, RunnableParallel

_schemas = importlib.import_module("04_Schemas")
LabFinding = _schemas.LabFinding
LaboratoryAnalysis = _schemas.LaboratoryAnalysis
SafetyScreening = _schemas.SafetyScreening
Severity = _schemas.Severity
Urgency = _schemas.Urgency

_lab = importlib.import_module("05_Services.laboratory_service")
screen_symptoms = importlib.import_module("02_Agents.safety_screener").screen_symptoms


# ---------------------------------------------------------------------------
# Branches
# ---------------------------------------------------------------------------
def analyze_system(labs: List[dict], system: str) -> List[LabFinding]:
    """Call the reference-range tool on every test of one system."""
    findings = []
    for lab in labs:
        key = _lab.find_test(lab["test"])
        if key is None or _lab.load_rules()["tests"][key]["system"] != system:
            continue
        interval = lab.get("reference_interval") or {}
        result = _lab.check_reference_range.invoke({
            "test": lab["test"], "value": lab["value"], "unit": lab["unit"],
            "lower": interval.get("lower"), "upper": interval.get("upper")})
        findings.append(LabFinding(**result))
    return findings


def estimate_egfr(labs: List[dict], demographics: dict) -> List[LabFinding]:
    """If creatinine is given but eGFR is not, calculate eGFR with the tool."""
    keys = {_lab.find_test(lab["test"]): lab for lab in labs}
    if "creatinine" not in keys or "egfr" in keys:
        return []
    creatinine = keys["creatinine"]
    converted = _lab.convert_units.invoke({"test": "creatinine", "value": creatinine["value"],
                                           "unit": creatinine["unit"]})
    if not converted["converted"] or demographics.get("age") is None:
        return []
    egfr = _lab.calculate_egfr.invoke({"creatinine_mg_dl": converted["value"],
                                       "age": demographics["age"],
                                       "sex": demographics.get("sex") or ""})
    if egfr is None:
        return []
    result = _lab.check_reference_range.invoke(
        {"test": "eGFR", "value": egfr, "unit": "mL/min/1.73m2"})
    result.update(test="eGFR (calculated, CKD-EPI 2021)",
                  note="Calculated from creatinine, age and sex.")
    return [LabFinding(**result)]


def renal_branch(x: dict) -> List[LabFinding]:
    return analyze_system(x["labs"], "renal") + estimate_egfr(x["labs"], x["demographics"])


def hepatic_branch(x: dict) -> List[LabFinding]:
    return analyze_system(x["labs"], "hepatic")


def out_of_scope_branch(x: dict) -> List[str]:
    return [lab["test"] for lab in x["labs"] if _lab.find_test(lab["test"]) is None]


# ---------------------------------------------------------------------------
# Combine
# ---------------------------------------------------------------------------
def combine_results(branches: dict) -> Tuple[LaboratoryAnalysis, SafetyScreening]:
    findings = branches["renal"] + branches["hepatic"]
    red_flags = list(branches["red_flags"])
    for f in findings:
        if f.severity == Severity.CRITICAL:
            red_flags.append(f"Critical value: {f.test} {f.value:g} {f.unit} ({f.flag.value})")

    if red_flags:
        urgency = Urgency.EMERGENCY
    elif any(f.severity == Severity.MARKED for f in findings):
        urgency = Urgency.PROMPT
    else:
        urgency = Urgency.ROUTINE

    analysis = LaboratoryAnalysis(findings=findings, out_of_scope_tests=branches["out_of_scope"])
    return analysis, SafetyScreening(urgency_level=urgency, red_flags=red_flags)


def build_lab_analysis_chain():
    """RunnableParallel with four branches | combine step."""
    parallel = RunnableParallel(
        renal=RunnableLambda(renal_branch),
        hepatic=RunnableLambda(hepatic_branch),
        red_flags=RunnableLambda(lambda x: screen_symptoms(x["text"])),
        out_of_scope=RunnableLambda(out_of_scope_branch),
    )
    return parallel | RunnableLambda(combine_results)


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------
class LaboratoryAgent:
    name = "laboratory_agent"

    def __init__(self):
        self.chain = build_lab_analysis_chain()

    def run(self, validated_data: Dict[str, Any]) -> Tuple[LaboratoryAnalysis, SafetyScreening]:
        symptoms = validated_data.get("symptoms") or {}
        text = " ".join(filter(None, [symptoms.get("description"),
                                      symptoms.get("additional_context")]))
        return self.chain.invoke({
            "labs": validated_data.get("laboratory_results") or [],
            "demographics": validated_data.get("demographics") or {},
            "text": text,
        })
