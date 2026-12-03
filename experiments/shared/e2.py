"""E2 - prompting strategies of the TriageRouterAgent.

Fixed: model (OLLAMA_MODEL_SMALL), production preset of the triage node
("deterministic": temperature 0.1, top-p 0.9, top-k 20), seed GLOBAL_SEED,
the structured-output schema of each strategy, and the case text.
Varied: strategy in {zero_shot, few_shot, cot}, through the existing
`TriageRouterAgent(strategy=...)` argument and its `classify(case_text)` method.

Input: `triage_case_text` of every case, i.e. the text the production router
sends to the LLM (build_case_text). The notebook checks that it equals the
text produced live by the current LaboratoryAgent.

Two outputs are scored for every case:
  llm_route         what the LLM itself answered (classify()). This is the
                    prompting comparison asked for in E2.
  guarded_route     what production would finally use: red flag -> EMERGENCY
                    without asking the LLM; otherwise the LLM route if it is
                    consistent with the lab findings, else the rule route.
                    Shows how much the deterministic guard hides LLM errors.

Output validity
  invalid_output    classify() raised (no parsable JSON / schema after the
                    built-in retry). Counted as a wrong prediction (route
                    "INVALID") for accuracy and in the confusion matrix.
  first_try_invalid the chain needed its parser retry (more than one real
                    model call), i.e. the first answer was not valid.
"""

from __future__ import annotations

import importlib
import time
import traceback
from typing import Any, Callable, Dict, List, Optional

from . import common

STRATEGIES = ["zero_shot", "few_shot", "cot"]
NODE = "triage_router"
INVALID = "INVALID"


def make_agent(strategy: str, seed: Optional[int] = common.GLOBAL_SEED):
    """Production TriageRouterAgent; only the strategy differs (seed fixed for reproducibility)."""
    triage = importlib.import_module("02_Agents.triage_router_agent")
    agent = triage.TriageRouterAgent(strategy=strategy, use_llm=True)
    agent._llm = common.with_seed(agent._get_llm(), seed)  # same model/preset, fixed seed
    return agent


def run(cases: List[Dict[str, Any]], strategies=STRATEGIES, n_repeats: int = 1,
        agent_factory: Callable[[str], Any] = make_agent,
        progress: Callable[[str], None] = print) -> List[Dict[str, Any]]:
    triage = importlib.import_module("02_Agents.triage_router_agent")
    prepared = {c["case_id"]: common.prepare_case(c) for c in cases}
    rows = []
    for strategy in strategies:
        agent = agent_factory(strategy)
        base_llm = agent._llm
        for rep in range(n_repeats):
            for case in cases:
                p = prepared[case["case_id"]]
                counter = common.LLMCallCounter()
                agent._llm = base_llm.with_config(callbacks=[counter])
                row = {"case_id": case["case_id"], "strategy": strategy, "repeat": rep + 1,
                       "expected_route": case["expected_route"],
                       "challenge_tags": ",".join(case.get("challenge_tags") or []),
                       "timestamp_utc": common.utc_now(), **common.effective_options(base_llm),
                       "error": None, "reasoning": None, "reason": None}
                start = time.perf_counter()
                try:
                    decision = agent.classify(case["triage_case_text"])
                    row["latency_s"] = time.perf_counter() - start
                    row["llm_route"] = decision.route.value
                    row["reason"] = decision.reason
                    row["reasoning"] = getattr(decision, "reasoning", None)
                    row["invalid_output"] = 0
                except Exception as exc:  # noqa: BLE001 - recorded as invalid output
                    row["latency_s"] = time.perf_counter() - start
                    kind = importlib.import_module(
                        "05_Services.ollama_service").classify_llm_error(exc)
                    row["llm_route"] = INVALID
                    row["invalid_output"] = 1
                    row["error"] = f"{type(exc).__name__}: {exc}"
                    row["error_kind"] = kind
                    row["traceback"] = traceback.format_exc()
                    if kind == "unavailable":
                        raise RuntimeError(f"Ollama became unavailable during E2: {exc}") from exc
                agent._llm = base_llm
                row["llm_calls"] = counter.n_calls
                row["first_try_invalid"] = int(counter.n_calls > 1 or row["invalid_output"])
                row["raw_outputs"] = counter.outputs()
                row["llm_correct"] = int(row["llm_route"] == case["expected_route"])
                row["guarded_route"] = guarded_route(row["llm_route"], p, triage)
                row["guarded_correct"] = int(row["guarded_route"] == case["expected_route"])
                rows.append(row)
                progress(f"{strategy:<9} {case['case_id']}: expected {case['expected_route']:<10}"
                         f" llm {row['llm_route']:<10} guarded {row['guarded_route']:<10}"
                         f" {row['latency_s']:.1f}s")
    return rows


def guarded_route(llm_route: str, prepared, triage) -> str:
    """Final route production would use for this LLM answer (TriageRouterAgent.run logic)."""
    schemas = importlib.import_module("04_Schemas")
    rule = triage.rule_based_route(prepared.analysis, prepared.safety)
    if rule == schemas.Route.EMERGENCY or llm_route == INVALID:
        return rule.value
    route = schemas.Route(llm_route)
    return route.value if triage.is_consistent(route, prepared.analysis) else rule.value


# ---------------------------------------------------------------------------
# Metrics (implemented here so no extra dependency is needed)
# ---------------------------------------------------------------------------
def confusion(y_true: List[str], y_pred: List[str], labels: List[str]) -> List[List[int]]:
    index = {l: i for i, l in enumerate(labels)}
    m = [[0] * len(labels) for _ in labels]
    for t, p in zip(y_true, y_pred):
        m[index[t]][index[p]] += 1
    return m


def per_route_metrics(y_true: List[str], y_pred: List[str]) -> Dict[str, Dict[str, float]]:
    out = {}
    for route in common.ROUTES:
        tp = sum(t == route and p == route for t, p in zip(y_true, y_pred))
        fp = sum(t != route and p == route for t, p in zip(y_true, y_pred))
        fn = sum(t == route and p != route for t, p in zip(y_true, y_pred))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        out[route] = {"precision": precision, "recall": recall, "f1": f1,
                      "support": sum(t == route for t in y_true)}
    return out


def aggregate(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    labels = common.ROUTES + [INVALID]
    out = {}
    for strategy in [s for s in STRATEGIES if any(r["strategy"] == s for r in rows)]:
        rs = [r for r in rows if r["strategy"] == strategy]
        y_true = [r["expected_route"] for r in rs]
        result = {"n_predictions": len(rs)}
        for kind in ("llm", "guarded"):
            y_pred = [r[f"{kind}_route"] for r in rs]
            per_route = per_route_metrics(y_true, y_pred)
            result[kind] = {
                "accuracy": sum(t == p for t, p in zip(y_true, y_pred)) / len(rs),
                "macro_f1": sum(v["f1"] for v in per_route.values()) / len(per_route),
                "per_route": per_route,
                "confusion_matrix": {"labels": labels,
                                     "matrix": confusion(y_true, y_pred, labels)},
            }
        lat = common.describe([r["latency_s"] for r in rs])
        result.update({
            "invalid_output_rate": sum(r["invalid_output"] for r in rs) / len(rs),
            "first_try_invalid_rate": sum(r["first_try_invalid"] for r in rs) / len(rs),
            "latency_mean_s": lat["mean"], "latency_std_s": lat["std"],
            "llm_calls_mean": common.describe([r["llm_calls"] for r in rs])["mean"],
            "model": rs[0].get("model"), "temperature": rs[0].get("temperature"),
            "top_p": rs[0].get("top_p"), "top_k": rs[0].get("top_k"), "seed": rs[0].get("seed"),
            "errors_by_case": {r["case_id"]: r["llm_route"] for r in rs if not r["llm_correct"]},
        })
        out[strategy] = result
    return out
