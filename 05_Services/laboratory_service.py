"""
Laboratory tools (course requirement R8: tool use).

Three LangChain tools that the laboratory agent calls. They are plain,
deterministic Python functions, so lab values are never interpreted by the LLM:

    convert_units          converts a value to the unit used in the rule table
    check_reference_range  flags a value as low / normal / high and grades it
    calculate_egfr         estimates kidney filtration (CKD-EPI 2021 equation)

The rule table (ranges, units, critical thresholds) lives in
06_Knowledge_Base/lab_reference.json.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from langchain_core.tools import tool

RULES_PATH = Path(__file__).resolve().parent.parent / "06_Knowledge_Base" / "lab_reference.json"


# ---------------------------------------------------------------------------
# Rule table helpers
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def load_rules() -> dict:
    """Read the rule table once and keep it in memory."""
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))


def normalize_unit(unit: str) -> str:
    """'µmol/L' -> 'umol/l', 'mL/min/1.73 m²' -> 'ml/min/1.73m2'."""
    return (unit.lower().replace(" ", "").replace("µ", "u").replace("μ", "u")
            .replace("²", "2"))


def _name_candidates(name: str) -> list:
    """'Estimated GFR (eGFR)' -> ['estimated gfr (egfr)', 'estimated gfr', 'egfr'].
    Lab reports often add the abbreviation in parentheses."""
    clean = " ".join(name.lower().strip().split())
    candidates = [clean]
    match = re.fullmatch(r"(.+?)\s*\((.+)\)", clean)
    if match:
        candidates += [match.group(1).strip(), match.group(2).strip()]
    return candidates


def find_test(name: str) -> Optional[str]:
    """Return the catalog key of a test name (e.g. 'Serum Creatinine' -> 'creatinine'),
    or None if the test is not one of the 10 tests in scope."""
    tests = load_rules()["tests"]
    for candidate in _name_candidates(name):
        for key, info in tests.items():
            if candidate in info["aliases"]:
                return key
    return None


# ---------------------------------------------------------------------------
# Tool 1: unit conversion
# ---------------------------------------------------------------------------
@tool
def convert_units(test: str, value: float, unit: str) -> dict:
    """Convert a lab value to the standard unit of the rule table.

    Returns {"value", "unit", "converted"}; "converted" is False when the unit
    is unknown, so the caller knows the value cannot be compared."""
    key = find_test(test)
    if key is None:
        return {"value": value, "unit": unit, "converted": False}
    info = load_rules()["tests"][key]
    if normalize_unit(unit) == normalize_unit(info["unit"]):
        return {"value": value, "unit": info["unit"], "converted": True}
    factor = info["conversions"].get(normalize_unit(unit))
    if factor is None:
        return {"value": value, "unit": unit, "converted": False}
    return {"value": round(value * factor, 3), "unit": info["unit"], "converted": True}


# ---------------------------------------------------------------------------
# Tool 2: reference range check
# ---------------------------------------------------------------------------
def _range_text(low: Optional[float], high: Optional[float], unit: str) -> str:
    """(0.6, 1.3, 'mg/dL') -> '0.6-1.3 mg/dL';  (60, None, ...) -> '>= 60 ...'."""
    if low is not None and high is not None:
        return f"{low}-{high} {unit}"
    return f">= {low} {unit}" if low is not None else f"<= {high} {unit}"


def _grade(value: float, low: Optional[float], high: Optional[float],
           critical: dict, factor: float) -> tuple[str, str]:
    """Return (flag, severity) for a value and its range."""
    if critical.get("high") is not None and value >= critical["high"]:
        return "high", "critical"
    if critical.get("low") is not None and value <= critical["low"]:
        return "low", "critical"
    if high is not None and value > high:
        return "high", "marked" if value > high * factor else "mild"
    if low is not None and value < low:
        return "low", "marked" if value < low / factor else "mild"
    return "normal", "none"


@tool
def check_reference_range(test: str, value: float, unit: str,
                          lower: Optional[float] = None,
                          upper: Optional[float] = None) -> dict:
    """Compare a lab value with its reference range.

    The range reported by the user (lower/upper) is used first; otherwise the
    range of the rule table. Severity: none, mild, marked (more than 3x outside
    the range) or critical (crosses a red-flag threshold)."""
    rules = load_rules()
    key = find_test(test)
    info = rules["tests"].get(key) if key else None
    result = {"test": test, "canonical_test": key, "system": info["system"] if info else None,
              "value": value, "unit": unit, "reference_range": None,
              "flag": "unknown", "severity": "none", "note": None}

    if info is None:
        result["note"] = "Test outside the scope (renal and hepatic panels only)."
        return result

    converted = convert_units.invoke({"test": test, "value": value, "unit": unit})
    critical = info["critical"] if converted["converted"] else {}
    std_value = converted["value"]

    if lower is not None or upper is not None:
        # User range is in the user's own unit: compare the raw value.
        low, high, compare = lower, upper, value
        result["reference_range"] = _range_text(lower, upper, unit) + " (reported)"
    elif converted["converted"]:
        low, high = info["range"]
        compare = std_value
        result["reference_range"] = _range_text(low, high, info["unit"])
    else:
        result["note"] = f"Unit '{unit}' not recognized for this test; expected {info['unit']}."
        return result

    flag, severity = _grade(compare, low, high, {}, rules["marked_factor"])
    # Critical thresholds always use the standard unit.
    if critical:
        c_flag, c_sev = _grade(std_value, None, None, critical, rules["marked_factor"])
        if c_sev == "critical":
            flag, severity = c_flag, c_sev
    result.update(flag=flag, severity=severity)
    return result


# ---------------------------------------------------------------------------
# Tool 3: eGFR calculation
# ---------------------------------------------------------------------------
@tool
def calculate_egfr(creatinine_mg_dl: float, age: int, sex: str) -> Optional[float]:
    """Estimate GFR (mL/min/1.73m2) with the CKD-EPI 2021 equation (no race term).

    eGFR = 142 * min(Scr/k, 1)^a * max(Scr/k, 1)^-1.200 * 0.9938^age * 1.012 [female]
    with k = 0.7 (female) or 0.9 (male), a = -0.241 (female) or -0.302 (male).
    Returns None when sex is not Female/Male or the inputs are not valid."""
    if creatinine_mg_dl <= 0 or age < 18 or sex not in ("Female", "Male"):
        return None
    female = sex == "Female"
    k, a = (0.7, -0.241) if female else (0.9, -0.302)
    ratio = creatinine_mg_dl / k
    egfr = 142 * min(ratio, 1) ** a * max(ratio, 1) ** -1.200 * 0.9938 ** age
    if female:
        egfr *= 1.012
    return round(egfr, 1)
