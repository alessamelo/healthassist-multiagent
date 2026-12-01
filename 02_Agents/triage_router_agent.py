"""
Triage Router Agent (R5: router with 4 named routes).

    EMERGENCY   red flag found            -> short emergency report
    RENAL       abnormal kidney values    -> renal evidence + report
    HEPATIC     abnormal liver values     -> hepatic evidence + report
    NEEDS_INFO  nothing abnormal in scope -> ask for more information

How the route is decided:
  1. Safety rule first: any red flag -> EMERGENCY (the LLM is not asked).
  2. Otherwise the small LLM classifies the case (zero-shot, few-shot or CoT
     prompt, see prompts.TRIAGE_PROMPTS; compared in experiment E2).
  3. Safety check: the LLM answer is accepted only if it is consistent with
     the lab findings; if not (or the LLM is unavailable) the rule route is used.

The LLM call is a sequential LCEL chain (R3): prompt | llm | JSON parser | Pydantic.
"""

from __future__ import annotations

import importlib
from typing import Any, Optional

from langchain_core.exceptions import OutputParserException
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.runnables import RunnableLambda

_schemas = importlib.import_module("04_Schemas")
Route = _schemas.Route
Severity = _schemas.Severity
TriageDecision = _schemas.TriageDecision
TriageResult = _schemas.TriageResult
TriageWithReasoning = _schemas.TriageWithReasoning

_ollama = importlib.import_module("05_Services.ollama_service")
TRIAGE_PROMPTS = importlib.import_module("02_Agents.prompts").TRIAGE_PROMPTS

SEVERITY_RANK = {Severity.NONE: 0, Severity.MILD: 1, Severity.MARKED: 2, Severity.CRITICAL: 3}


# ---------------------------------------------------------------------------
# Rule-based route (safety rules + fallback)
# ---------------------------------------------------------------------------
def rule_based_route(analysis, safety) -> Route:
    if safety.red_flags:
        return Route.EMERGENCY
    renal, hepatic = analysis.abnormal("renal"), analysis.abnormal("hepatic")
    if not renal and not hepatic:
        return Route.NEEDS_INFO

    def score(findings):  # (worst severity, number of abnormal values)
        return (max((SEVERITY_RANK[f.severity] for f in findings), default=0), len(findings))

    return Route.RENAL if score(renal) >= score(hepatic) else Route.HEPATIC


def is_consistent(route: Route, analysis) -> bool:
    """Is the LLM route possible given the findings? (EMERGENCY is always
    accepted: the LLM may raise the urgency, never lower it.)"""
    if route == Route.EMERGENCY:
        return True
    if route == Route.NEEDS_INFO:
        return not analysis.abnormal()
    return bool(analysis.abnormal(route.value.lower()))


# ---------------------------------------------------------------------------
# Case description given to the LLM
# ---------------------------------------------------------------------------
def build_case_text(analysis, safety) -> str:
    abnormal = "; ".join(f"{f.test} {f.value:g} {f.unit} ({f.flag.value}, {f.severity.value})"
                         for f in analysis.abnormal()) or "none"
    lines = [f"Red flags: {', '.join(safety.red_flags) or 'none'}",
             f"Abnormal values: {abnormal}"]
    if analysis.out_of_scope_tests:
        lines.append(f"Out-of-scope tests: {', '.join(analysis.out_of_scope_tests)}")
    return "\n".join(lines)


def build_triage_chain(llm, strategy: str = "few_shot"):
    """prompt | llm | JSON parser | Pydantic validation (retried once)."""
    schema = TriageWithReasoning if strategy == "cot" else TriageDecision
    parser = JsonOutputParser(pydantic_object=schema)
    prompt = TRIAGE_PROMPTS[strategy].partial(format_instructions=parser.get_format_instructions())
    return (prompt | llm | parser | RunnableLambda(schema.model_validate)).with_retry(
        retry_if_exception_type=(OutputParserException, ValueError),
        stop_after_attempt=2, wait_exponential_jitter=False)


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------
class TriageRouterAgent:
    name = "triage_router"

    def __init__(self, llm: Optional[Any] = None, strategy: str = "few_shot",
                 use_llm: Optional[bool] = None, preset: Optional[str] = None):
        self.strategy = strategy
        self._llm, self._use_llm, self._preset = llm, use_llm, preset

    def _get_llm(self):
        if self._llm is None:
            schema = TriageWithReasoning if self.strategy == "cot" else TriageDecision
            self._llm = _ollama.get_chat_model("triage_router", preset=self._preset,
                                               output_schema=schema.model_json_schema())
        return self._llm

    def classify(self, case_text: str):
        """Ask the LLM only (used by the agent and by experiment E2)."""
        return build_triage_chain(self._get_llm(), self.strategy).invoke({"case": case_text})

    def run(self, analysis, safety) -> TriageResult:
        rule_route = rule_based_route(analysis, safety)
        if rule_route == Route.EMERGENCY:
            return TriageResult(route=rule_route, decided_by="rule",
                                reason="A red flag was found: " + "; ".join(safety.red_flags))

        use_llm = self._use_llm if self._use_llm is not None else _ollama.llm_enabled()
        if use_llm:
            try:
                decision = self.classify(build_case_text(analysis, safety))
            except Exception as exc:  # noqa: BLE001 - Ollama down or bad output
                if _ollama.classify_llm_error(exc) is None:
                    raise
            else:
                if is_consistent(decision.route, analysis):
                    return TriageResult(route=decision.route, reason=decision.reason,
                                        decided_by="llm", llm_route=decision.route)
                return TriageResult(route=rule_route, decided_by="rule_fallback",
                                    llm_route=decision.route,
                                    reason=f"LLM proposed {decision.route.value}, which does "
                                           "not match the lab findings; rule route used.")

        return TriageResult(route=rule_route, decided_by="rule_fallback",
                            reason="Route chosen by the severity rules (LLM not used).")
