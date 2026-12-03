"""E1 - inference parameters of the ReportWriterAgent node.

Fixed: node (ReportWriterAgent), model (OLLAMA_MODEL_LARGE), prompt
(REPORT_WRITER_PROMPT), structured-output schema (ReportDraft), inputs
(lab analysis + retrieved evidence, computed ONCE per case and reused).
Varied: the inference preset (deterministic / balanced / creative), applied
through the agent's existing `preset=` argument. Production presets are not
modified. Each run uses its own sampling seed (seed = 1000*run + case index),
so runs are independent of each other but the whole experiment is reproducible.

Scoring (defined before any run; deterministic, no LLM judge)
-------------------------------------------------------------
For a case routed to SYSTEM (RENAL or HEPATIC), the expected findings are the
test set's `expected_abnormal_findings` with system == SYSTEM.

  valid_output      1 if the LLM answer was parsed into a ReportDraft
                    (generated_by == "llm"), else 0 (template fallback).
  citation_valid    1 if evidence_checker.check_report(...) passes: at least
                    one explanation, every explanation cites >= 1 source id,
                    and every cited id exists in the retrieved evidence.
  coverage          share of expected findings named in an explanation's
                    `finding` field (alias match against lab_reference.json).
                    The schema allows at most 3 explanations, so the
                    denominator is min(#expected findings, 3).
  precision         share of explanations whose `finding` names an expected
                    abnormal test (penalises explaining normal / other values).
  quality_score     0 if valid_output == 0, else the mean of
                    citation_valid, coverage and precision (range 0-1).

Consistency (per case and configuration, over the 3 runs)
  text_similarity   mean pairwise difflib ratio of the report text
                    (summary + explanations + next steps), 0-1.
  finding_jaccard   mean pairwise Jaccard index of the sets of expected
                    findings covered (same content even if worded differently).
  quality_std       standard deviation of quality_score across runs.
"""

from __future__ import annotations

import difflib
import importlib
import itertools
import re
import time
import traceback
from typing import Any, Callable, Dict, List, Optional

from . import common

CONFIGS = ["deterministic", "balanced", "creative"]
N_RUNS = 3
NODE = "report_writer"


# ---------------------------------------------------------------------------
# Case selection and fixed inputs
# ---------------------------------------------------------------------------
def select_cases(cases: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The report writer only runs on RENAL / HEPATIC routes of the full workflow.
    TC20 has expected_route RENAL but stops at input validation, so it is excluded."""
    return [c for c in cases if c.get("expected_workflow_route") in ("RENAL", "HEPATIC")]


def build_fixed_inputs(case: Dict[str, Any], retriever: Optional[Any] = None) -> Dict[str, Any]:
    """Validation + lab analysis (rules) + retrieval (embeddings), done once per case."""
    prepared = common.prepare_case(case)
    if prepared.validated_data is None:
        raise ValueError(f"{case['case_id']} does not pass input validation.")
    route = importlib.import_module("04_Schemas").Route(case["expected_workflow_route"])
    if retriever is None:
        retriever = importlib.import_module(
            "02_Agents.medical_retrieval_agent").MedicalRetrievalAgent()
    symptoms = (prepared.validated_data.get("symptoms") or {}).get("description") or ""
    evidence = retriever.run(prepared.analysis, route.value.lower(), symptoms)
    return {"case": case, "route": route, "data": prepared.validated_data,
            "analysis": prepared.analysis, "safety": prepared.safety, "evidence": evidence}


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------
def _aliases() -> Dict[str, List[str]]:
    rules = importlib.import_module("05_Services.laboratory_service").load_rules()["tests"]
    out = {}
    for key, info in rules.items():
        names = {key, key.replace("_", " ")} | {a.lower() for a in info["aliases"]}
        out[key] = sorted(names, key=len, reverse=True)
    out["total_bilirubin"] = sorted(set(out["total_bilirubin"]) | {"bilirubin"},
                                    key=len, reverse=True)
    out["alp"] = sorted(set(out["alp"]) | {"alkaline phosphatase"}, key=len, reverse=True)
    return out


def tests_named(text: str, aliases: Dict[str, List[str]]) -> set:
    """Catalog keys of the in-scope tests named in `text` (whole-word match)."""
    text = (text or "").lower()
    return {key for key, names in aliases.items()
            if any(re.search(rf"(?<![a-z]){re.escape(n)}(?![a-z])", text) for n in names)}


def report_text(report) -> str:
    parts = [report.clinical_integration]
    parts += [f"{e.finding}: {e.explanation}" for e in report.explanations]
    parts += list(report.recommendations.next_steps)
    return "\n".join(parts)


def score_report(report, evidence, case: Dict[str, Any], route: str,
                 aliases: Optional[Dict[str, List[str]]] = None) -> Dict[str, Any]:
    aliases = aliases or _aliases()
    checker = importlib.import_module("02_Agents.evidence_checker")
    check = checker.check_report(report, evidence, attempt=1)
    expected = {f["canonical_test"] for f in case["expected_abnormal_findings"]
                if f["system"] == route.lower()}
    explained = [tests_named(e.finding, aliases) for e in report.explanations]
    covered = expected & set().union(*explained) if explained else set()
    valid = int(report.generated_by == "llm")
    coverage = len(covered) / min(len(expected), 3) if expected else None
    precision = (sum(bool(s & expected) for s in explained) / len(explained)
                 if explained else 0.0)
    citation = int(check.passed)
    parts = [citation, precision] + ([min(coverage, 1.0)] if coverage is not None else [])
    quality = (sum(parts) / len(parts)) if valid else 0.0
    return {"valid_output": valid, "citation_valid": citation,
            "citation_problems": check.problems, "n_explanations": len(report.explanations),
            "expected_findings": sorted(expected), "covered_findings": sorted(covered),
            "coverage": coverage, "precision": precision, "quality_score": quality}


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
def make_llm(preset: str, seed: Optional[int]):
    """The production report-writer model with only the preset (and seed) changed."""
    ollama = importlib.import_module("05_Services.ollama_service")
    schemas = importlib.import_module("04_Schemas")
    llm = ollama.get_chat_model(NODE, preset=preset,
                                output_schema=schemas.ReportDraft.model_json_schema())
    return common.with_seed(llm, seed)


def run(fixed_inputs: List[Dict[str, Any]], configs=CONFIGS, n_runs: int = N_RUNS,
        llm_factory: Callable[[str, Optional[int]], Any] = make_llm,
        progress: Callable[[str], None] = print) -> List[Dict[str, Any]]:
    """Execute the node for every case x configuration x run. Returns one row per run."""
    writer_mod = importlib.import_module("02_Agents.report_writer_agent")
    aliases = _aliases()
    rows = []
    for ci, fx in enumerate(fixed_inputs):
        case = fx["case"]
        for preset in configs:
            for r in range(n_runs):
                seed = 1000 * (r + 1) + ci
                llm = llm_factory(preset, seed)
                counter = common.LLMCallCounter()
                # Counter attached to the model so every real request is recorded.
                agent = writer_mod.ReportWriterAgent(
                    llm=llm.with_config(callbacks=[counter]), use_llm=True)
                row = {"case_id": case["case_id"], "route": fx["route"].value,
                       "config": preset, "run": r + 1, "seed": seed,
                       "timestamp_utc": common.utc_now(), **common.effective_options(llm),
                       "n_evidence": len(fx["evidence"]), "error": None}
                start = time.perf_counter()
                try:
                    # Same entry point the workflow uses (first attempt, no feedback).
                    report = agent.run(fx["route"], fx["analysis"], fx["safety"],
                                       fx["evidence"], fx["data"], [])
                    row["latency_s"] = time.perf_counter() - start
                    row.update(score_report(report, fx["evidence"], case, fx["route"].value,
                                            aliases))
                    row["generated_by"] = report.generated_by
                    row["report_text"] = report_text(report)
                    row["report"] = report.model_dump(mode="json")
                except Exception as exc:  # noqa: BLE001 - recorded, run continues
                    row["latency_s"] = time.perf_counter() - start
                    row["error"] = f"{type(exc).__name__}: {exc}"
                    row["traceback"] = traceback.format_exc()
                    row.update({"valid_output": 0, "citation_valid": 0, "quality_score": 0.0,
                                "n_explanations": 0, "covered_findings": [],
                                "report_text": ""})
                row["llm_calls"] = counter.n_calls
                row["llm_errors"] = [c["error"] for c in counter.calls if c["error"]]
                row["raw_outputs"] = counter.outputs()
                rows.append(row)
                progress(f"{case['case_id']} {preset:<13} run {r + 1}: "
                         f"quality={row['quality_score']:.2f} "
                         f"cite={row['citation_valid']} {row['latency_s']:.1f}s"
                         + (f"  ERROR {row['error']}" if row["error"] else ""))
    return rows


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------
def _pairwise(values, fn):
    pairs = list(itertools.combinations(values, 2))
    return sum(fn(a, b) for a, b in pairs) / len(pairs) if pairs else None


def _jaccard(a, b):
    a, b = set(a), set(b)
    return 1.0 if not a and not b else len(a & b) / len(a | b)


def consistency(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One row per (case, configuration)."""
    import statistics
    out = []
    keys = sorted({(r["case_id"], r["config"]) for r in rows})
    for case_id, config in keys:
        group = [r for r in rows if r["case_id"] == case_id and r["config"] == config]
        texts = [r["report_text"] for r in group]
        out.append({
            "case_id": case_id, "config": config, "n_runs": len(group),
            "text_similarity": _pairwise(
                texts, lambda a, b: difflib.SequenceMatcher(None, a, b).ratio()),
            "finding_jaccard": _pairwise([r["covered_findings"] for r in group], _jaccard),
            "quality_std": statistics.pstdev([r["quality_score"] for r in group])
            if len(group) > 1 else 0.0,
            "citation_agreement": int(len({r["citation_valid"] for r in group}) == 1),
        })
    return out


def aggregate(rows: List[Dict[str, Any]], cons: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for config in [c for c in CONFIGS if any(r["config"] == c for r in rows)]:
        rs = [r for r in rows if r["config"] == config]
        cs = [c for c in cons if c["config"] == config]
        lat = common.describe([r["latency_s"] for r in rs])
        q = common.describe([r["quality_score"] for r in rs])
        out.append({
            "config": config,
            "temperature": rs[0].get("temperature"), "top_p": rs[0].get("top_p"),
            "top_k": rs[0].get("top_k"), "model": rs[0].get("model"),
            "n_runs": len(rs), "n_errors": sum(bool(r["error"]) for r in rs),
            "valid_output_rate": sum(r["valid_output"] for r in rs) / len(rs),
            "quality_mean": q["mean"], "quality_std": q["std"],
            "citation_pass_rate": sum(r["citation_valid"] for r in rs) / len(rs),
            "coverage_mean": common.describe([r.get("coverage") for r in rs])["mean"],
            "precision_mean": common.describe([r.get("precision") for r in rs])["mean"],
            "explanations_mean": common.describe([r["n_explanations"] for r in rs])["mean"],
            "text_similarity_mean": common.describe([c["text_similarity"] for c in cs])["mean"],
            "finding_jaccard_mean": common.describe([c["finding_jaccard"] for c in cs])["mean"],
            "quality_std_within_case": common.describe([c["quality_std"] for c in cs])["mean"],
            "latency_mean_s": lat["mean"], "latency_std_s": lat["std"],
            "llm_calls_mean": common.describe([r["llm_calls"] for r in rs])["mean"],
        })
    return out
