"""E3 - contribution of the reflection/retry loop of the LangGraph workflow.

Condition A  full workflow       build_workflow(...)                          (2 attempts)
Condition B  retry disabled      build_workflow(..., max_report_attempts=1)   (1 attempt)

Both conditions use the same agents, router, prompts, presets, retriever and
inputs. The LLM-backed agents (symptom extraction, triage router, report
writer) are created once per repeat with the production model and preset and
a fixed sampling seed, and the SAME agent objects are given to both graphs.
So the first report-writer attempt is identical in A and B (paired design) and
the only intended difference is what happens after a failed evidence check:
A retries once with the checker's feedback, B goes straight to the last-resort
pruning (remove_unsupported), exactly as A does after its second failure.

Success criteria per case (all taken from the test set, except the citation rule)
  validation  ValidationReport.status == expected_validation_status
  route       triage route == expected_workflow_route; when that is null (TC20)
              the workflow must stop at validation (no route)
  urgency     SafetyScreening.urgency_level == expected_urgency; not applicable
              when the workflow stops at validation (lab agent never runs), the
              test set gives expected_urgency only from the lab analysis
  citations   only when the report writer ran (RENAL / HEPATIC): the last
              evidence check passed. The test set has no expected citation
              field; this criterion is the system's own evidence-checker rule.
  success     every applicable criterion is satisfied (non-applicable = ignored)
"""

from __future__ import annotations

import importlib
import json
import time
import traceback
from typing import Any, Callable, Dict, List, Optional

from . import common

CONDITIONS = {"A_full_retry": None, "B_no_retry": 1}
REPORT_ROUTES = ("RENAL", "HEPATIC")


def make_agents(seed: int) -> Dict[str, Any]:
    """Production agents with their production model/preset and a fixed seed."""
    pda = importlib.import_module("02_Agents.patient_data_agent").PatientDataAgent(use_llm=True)
    pda._llm = common.with_seed(pda._get_llm(), seed)
    router = importlib.import_module("02_Agents.triage_router_agent").TriageRouterAgent(
        use_llm=True)
    router._llm = common.with_seed(router._get_llm(), seed)
    writer = importlib.import_module("02_Agents.report_writer_agent").ReportWriterAgent(
        use_llm=True)
    writer._llm = common.with_seed(writer._get_llm(), seed)
    return {"patient_agent": pda, "router": router, "writer": writer}


def build_graphs(agents: Dict[str, Any]) -> Dict[str, Any]:
    workflow = importlib.import_module("03_Orchestrator.workflow")
    return {name: workflow.build_workflow(**agents, max_report_attempts=limit)
            for name, limit in CONDITIONS.items()}


# ---------------------------------------------------------------------------
# One traced execution
# ---------------------------------------------------------------------------
def _compact(node: str, update: Dict[str, Any]) -> Dict[str, Any]:
    """Keep the part of a node update that matters for the trace."""
    keep = {}
    for key, value in update.items():
        if key in ("patient_summary", "response"):
            keep[key] = "<omitted>"
        elif key == "retrieved_evidence":
            keep[key] = [{"source_id": c.source_id, "title": c.title, "score": c.score}
                         for c in value]
        else:
            keep[key] = common.to_jsonable(value)
    return {"node": node, "update": keep}


def run_case(graph, case: Dict[str, Any], condition: str) -> Dict[str, Any]:
    routing = importlib.import_module("03_Orchestrator.routing")
    counter = common.LLMCallCounter()
    trace, state, error = [], {}, None
    start = time.perf_counter()
    try:
        for mode, chunk in graph.stream({"patient_data": common.case_payload(case)},
                                        config={"callbacks": [counter]},
                                        stream_mode=["updates", "values"]):
            if mode == "updates":
                for node, update in chunk.items():
                    trace.append(_compact(node, update or {}))
            else:
                state = chunk
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
        state.setdefault("_traceback", traceback.format_exc())
    latency = time.perf_counter() - start
    response = routing.build_response(state) if state else None
    return {"condition": condition, "case": case, "state": state, "response": response,
            "trace": trace, "nodes": [t["node"] for t in trace], "latency_s": latency,
            "llm_calls": counter.n_calls, "llm_calls_by_node": counter.by_node(),
            "llm_call_log": [{k: v for k, v in c.items() if k != "started"}
                             for c in counter.calls],
            "exception": error}


def evaluate(result: Dict[str, Any]) -> Dict[str, Any]:
    case, state, trace = result["case"], result["state"], result["trace"]
    validation = state.get("validation")
    triage, safety = state.get("triage"), state.get("safety_screening")
    report = state.get("final_report")
    checks = [t["update"]["evidence_check"] for t in trace
              if t["node"] == "evidence_checker" and "evidence_check" in t["update"]]
    predicted = triage.route.value if triage else None
    urgency = safety.urgency_level.value if safety else None
    expected_route = case["expected_workflow_route"]

    validation_ok = bool(validation) and validation.status.value == case[
        "expected_validation_status"]
    route_ok = predicted is None if expected_route is None else predicted == expected_route
    urgency_ok = None if expected_route is None else urgency == case["expected_urgency"]
    writer_ran = "report_writer" in result["nodes"]
    citation_ok = bool(checks) and checks[-1]["passed"] if writer_ran else None
    retried = len(checks) > 1
    success = (validation_ok and route_ok and urgency_ok is not False
               and citation_ok is not False and result["exception"] is None
               and state.get("error") is None)
    return {
        "condition": result["condition"], "case_id": case["case_id"],
        "case_type": case.get("case_type"),
        "expected_workflow_route": expected_route, "predicted_route": predicted,
        "decided_by": triage.decided_by if triage else None,
        "llm_route": triage.llm_route.value if triage and triage.llm_route else None,
        "expected_urgency": case["expected_urgency"], "urgency": urgency,
        "expected_validation_status": case["expected_validation_status"],
        "validation_status": validation.status.value if validation else None,
        "workflow_status": result["response"].status.value if result["response"] else None,
        "route_correct": route_ok, "urgency_correct": urgency_ok,
        "validation_correct": validation_ok,
        "citation_applicable": writer_ran, "citation_pass": citation_ok,
        "first_check_passed": checks[0]["passed"] if checks else None,
        "report_attempts": state.get("report_attempts", 0), "retried": retried,
        "recovered": (retried and checks[-1]["passed"]) if writer_ran else None,
        "check_problems": [c["problems"] for c in checks],
        "n_evidence": len(state.get("retrieved_evidence") or []),
        "final_explanations": len(report.explanations) if report else None,
        "report_generated_by": report.generated_by if report else None,
        "success": success, "llm_calls": result["llm_calls"],
        "llm_calls_by_node": json.dumps(result["llm_calls_by_node"]),
        "latency_s": result["latency_s"], "nodes_visited": " > ".join(result["nodes"]),
        "workflow_error": common.to_jsonable(state.get("error")),
        "exception": result["exception"], "timestamp_utc": common.utc_now(),
    }


def run(cases: List[Dict[str, Any]], n_repeats: int = 1,
        agents_factory: Callable[[int], Dict[str, Any]] = make_agents,
        progress: Callable[[str], None] = print):
    """Returns (rows, traces). Cases run A then B with the same agents."""
    rows, traces = [], []
    for rep in range(n_repeats):
        seed = common.GLOBAL_SEED + rep
        graphs = build_graphs(agents_factory(seed))
        for case in cases:
            for condition, graph in graphs.items():
                result = run_case(graph, case, condition)
                row = {**evaluate(result), "repeat": rep + 1, "seed": seed}
                rows.append(row)
                traces.append({"condition": condition, "repeat": rep + 1, "seed": seed,
                               "case_id": case["case_id"], "nodes": result["nodes"],
                               "trace": result["trace"], "llm_call_log": result["llm_call_log"],
                               "final_report": common.to_jsonable(
                                   result["state"].get("final_report")),
                               "exception": result["exception"]})
                progress(f"{condition:<13} {case['case_id']}: route {row['predicted_route']} "
                         f"(exp {row['expected_workflow_route']}) attempts "
                         f"{row['report_attempts']} cite {row['citation_pass']} "
                         f"success {row['success']} calls {row['llm_calls']} "
                         f"{row['latency_s']:.1f}s")
    return rows, traces


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------
def _rate(values) -> Optional[float]:
    values = [v for v in values if v is not None]
    return sum(bool(v) for v in values) / len(values) if values else None


def aggregate(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    out = {}
    for condition in CONDITIONS:
        rs = [r for r in rows if r["condition"] == condition]
        if not rs:
            continue
        writer_rows = [r for r in rs if r["citation_applicable"]]
        retried = [r for r in writer_rows if r["retried"]]
        lat = common.describe([r["latency_s"] for r in rs])
        out[condition] = {
            "n_runs": len(rs), "n_report_cases": len(writer_rows),
            "success_rate": _rate(r["success"] for r in rs),
            "route_correct_rate": _rate(r["route_correct"] for r in rs),
            "urgency_correct_rate": _rate(r["urgency_correct"] for r in rs),
            "validation_correct_rate": _rate(r["validation_correct"] for r in rs),
            "citation_pass_rate": _rate(r["citation_pass"] for r in writer_rows),
            "first_attempt_citation_pass_rate": _rate(r["first_check_passed"]
                                                      for r in writer_rows),
            "retry_frequency": len(retried) / len(writer_rows) if writer_rows else None,
            "recovery_rate_after_retry": _rate(r["recovered"] for r in retried)
            if retried else None,
            "llm_calls_mean": common.describe([r["llm_calls"] for r in rs])["mean"],
            "llm_calls_mean_report_cases": common.describe(
                [r["llm_calls"] for r in writer_rows])["mean"],
            "latency_mean_s": lat["mean"], "latency_std_s": lat["std"],
            "latency_mean_report_cases_s": common.describe(
                [r["latency_s"] for r in writer_rows])["mean"],
            "n_exceptions": sum(bool(r["exception"] or r["workflow_error"]) for r in rs),
            "failed_cases": [r["case_id"] for r in rs if not r["success"]],
        }
    return out


# ---------------------------------------------------------------------------
# failure_case.md, written only from what was actually recorded
# ---------------------------------------------------------------------------
def _pick_failure(rows, traces):
    def trace_of(row):
        return next(t for t in traces if t["condition"] == row["condition"]
                    and t["case_id"] == row["case_id"] and t["repeat"] == row["repeat"])
    a_rows = [r for r in rows if r["condition"] == "A_full_retry"]
    for r in a_rows:                       # 1. evidence check failed -> retry loop used
        if r["first_check_passed"] is False:
            return "citation", r, trace_of(r)
    for r in rows:                         # 2. LLM route rejected by the deterministic guard
        if r["decided_by"] == "rule_fallback" and r["llm_route"] \
                and r["llm_route"] != r["predicted_route"]:
            return "routing", r, trace_of(r)
    for r in rows:                         # 3. any case that missed its criteria
        if not r["success"]:
            return "criteria", r, trace_of(r)
    return None, None, None


def _block(obj) -> str:
    return "```json\n" + json.dumps(common.to_jsonable(obj), indent=2, ensure_ascii=False) \
        + "\n```"


def write_failure_case(rows, traces, cases, path, metadata: Dict[str, Any]) -> Optional[str]:
    kind, row, trace = _pick_failure(rows, traces)
    header = ("# Documented failure (generated from an actual E3 execution)\n\n"
              f"Generated at {common.utc_now()} by `experiments/E3/E3_agent_strategies.ipynb` "
              f"from the recorded run (models: {metadata.get('configured_models')}, "
              f"commit {metadata.get('repository_commit')}, smoke run: "
              f"{metadata.get('smoke_run')}). Every value below is copied from the saved "
              "state and trace (`experiments/E3/results/e3_traces.jsonl`); nothing is "
              "written by hand.\n\n")
    if kind is None:
        path.write_text(header + "No failure was observed in this execution: every case "
                        "met its criteria, no evidence check failed and no LLM route was "
                        "rejected. Re-run with more repeats to look for one.\n",
                        encoding="utf-8")
        return None

    case = next(c for c in cases if c["case_id"] == row["case_id"])
    other = next((r for r in rows if r["case_id"] == row["case_id"]
                  and r["repeat"] == row["repeat"] and r["condition"] != row["condition"]),
                 None)
    relevant = [t for t in trace["trace"]
                if t["node"] in ("triage_router", "report_writer", "evidence_checker",
                                 "renal_retrieval", "hepatic_retrieval")]
    expected = {k: case[k] for k in ("expected_validation_status", "expected_workflow_route",
                                     "expected_urgency", "expected_red_flags",
                                     "expected_abnormal_findings")}
    actual = {k: row[k] for k in ("validation_status", "predicted_route", "decided_by",
                                  "llm_route", "urgency", "report_attempts",
                                  "check_problems", "citation_pass", "final_explanations",
                                  "report_generated_by", "success")}
    actual["final_report"] = trace["final_report"]

    if kind == "citation":
        problems = row["check_problems"][0]
        error = ("The evidence checker rejected the first report draft:\n"
                 + "\n".join(f"- {p}" for p in problems))
        cause = ("The report-writer LLM produced explanations whose citations do not satisfy "
                 "the grounding rule (see the problems above, copied from the "
                 "EvidenceCheck). The model generates `source_ids` as free text; nothing "
                 "in the JSON schema restricts them to the ids of the retrieved chunks.")
        fix = ("Reflection/retry loop (R7): `route_after_check` sent the case back to "
               "`report_writer` with the checker's problems appended to the prompt "
               "('YOUR PREVIOUS ANSWER HAD THESE PROBLEMS, FIX THEM'). If the second "
               "attempt also fails, `remove_unsupported` drops unsupported explanations.")
        ok = row["citation_pass"]
        outcome = ("Yes: the second draft passed the evidence check." if ok else
                   "No: the second draft also failed; unsupported explanations were "
                   "removed and 'Insufficient evidence' was added to the report.")
        if other is not None:
            outcome += (f"\n\nSame case without retry (condition {other['condition']}): "
                        f"citation pass = {other['citation_pass']}, final explanations = "
                        f"{other['final_explanations']}.")
        limits = ("- The retry is limited to one extra attempt (MAX_ATTEMPTS = 2).\n"
                  "- The checker validates that cited ids exist, not that the explanation "
                  "text is actually supported by the cited passage.\n"
                  "- Pruning can leave a report with fewer explanations than abnormal values.")
    elif kind == "routing":
        error = (f"The LLM router proposed {row['llm_route']}, but the laboratory findings "
                 f"support {row['predicted_route']} (expected {row['expected_workflow_route']}).")
        cause = ("The small router model mapped the case text to a route that is not "
                 "consistent with the abnormal values (is_consistent() returned False).")
        fix = ("Deterministic guard in TriageRouterAgent.run: an LLM route that does not "
               "match the lab findings is replaced by rule_based_route (decided_by = "
               "'rule_fallback').")
        ok = row["route_correct"]
        outcome = "Yes: the final route is correct." if ok else "No: the final route is wrong."
        limits = ("- The guard only rejects routes that contradict the findings; it cannot "
                  "choose between RENAL and HEPATIC when both systems are abnormal.\n"
                  "- The LLM call still costs latency even when its answer is discarded.")
    else:
        failed = [k for k in ("validation_correct", "route_correct", "urgency_correct",
                              "citation_pass") if row[k] is False]
        error = f"Criteria not met: {', '.join(failed)}; exception: {row['exception']}; " \
                f"workflow error: {row['workflow_error']}."
        cause = "See the trace below; no corrective mechanism of the workflow applied."
        fix = "None applied automatically for this kind of failure."
        ok = False
        outcome = "No."
        limits = "- This failure is not covered by the router guard or the retry loop."

    text = header + "\n".join([
        f"## 1. Test-case identifier\n\n`{row['case_id']}` (condition `{row['condition']}`, "
        f"repeat {row['repeat']}, seed {row['seed']}; challenge tags: "
        f"{case.get('challenge_tags') or 'none'})\n",
        "## 2. Original input\n\n" + _block(common.case_payload(case)) + "\n",
        "## 3. Expected output (from experiments/test_cases.json)\n\n" + _block(expected) + "\n",
        "## 4. Actual output\n\n" + _block(actual) + "\n",
        f"## 5. LangGraph nodes visited\n\n`{' > '.join(trace['nodes'])}`\n",
        "## 6. Execution trace (graph.stream updates, relevant nodes) and LLM calls\n\n"
        + _block(relevant) + "\n\nLLM calls recorded by the callback handler:\n\n"
        + _block([{k: c[k] for k in ("node", "model", "latency_s", "error")}
                  for c in trace["llm_call_log"]]) + "\n",
        f"## 7. Error or inconsistency\n\n{error}\n",
        f"## 8. Root cause\n\n{cause}\n",
        f"## 9. Corrective mechanism\n\n{fix}\n",
        f"## 10. Did the correction succeed?\n\n{outcome}\n",
        f"## 11. Remaining limitations\n\n{limits}\n",
    ])
    path.write_text(text, encoding="utf-8")
    return row["case_id"]
