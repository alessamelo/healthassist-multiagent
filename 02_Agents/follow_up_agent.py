"""
Follow-up Agent (R6: conversation memory).

After the report is ready the user can ask questions such as
"What is ALT?" or "Why is my case routine?". The agent remembers the
previous turns of the same session, so "and the other value?" also works.

Memory uses LangGraph's built-in persistence: a one-node graph whose
checkpointer (InMemorySaver) stores the message list of every thread_id.

    START -> answer -> END        state = {messages, report}
    answer: FOLLOW_UP_PROMPT | llm

The report context is stored once in the graph state of each thread (first
question) and reused on the following turns, so it is not repeated in every
message. Memory lives in RAM: it is lost when the process restarts.

Used by the CLI (03_Orchestrator/cli.py) and the Streamlit report view
(01_Frontend/components/follow_up_chat.py).
"""

from __future__ import annotations

import importlib
import json
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, RemoveMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph

_ollama = importlib.import_module("05_Services.ollama_service")
FOLLOW_UP_PROMPT = importlib.import_module("02_Agents.prompts").FOLLOW_UP_PROMPT

MAX_QUESTION_CHARS = 1000


class FollowUpError(Exception):
    """A follow-up question could not be answered.

    kind:
        empty_question   the question is empty
        missing_context  no report is stored for this conversation
        unavailable      Ollama is not reachable or the LLM is disabled
        failed           the model answered, but the answer could not be used
    """

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


class FollowUpState(MessagesState):
    """`messages` (from MessagesState) is appended to on every turn, not replaced."""
    report: str


# ---------------------------------------------------------------------------
# Report context
# ---------------------------------------------------------------------------
def _plain(value: Any) -> Any:
    """Pydantic models (and containers of them) -> plain JSON-like Python."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def build_report_context(result: Any) -> Dict[str, Any]:
    """Compact report context for the follow-up agent, taken ONLY from the
    workflow output (final state or WorkflowResponse). Nothing is added.

    Keeps what a user can ask about: the final report, the laboratory findings,
    the safety screening, the route and the titles of the cited sources
    (the source text itself is left out to keep the prompt short)."""
    data = _plain(result)
    if not isinstance(data, dict):
        return {}

    context: Dict[str, Any] = {}
    patient = data.get("patient_data")
    if not isinstance(patient, dict):
        validation = data.get("validation") or {}
        patient = validation.get("validated_data") if isinstance(validation, dict) else None
    if isinstance(patient, dict):
        demo = patient.get("demographics") or {}
        symptoms = patient.get("symptoms") or {}
        context["patient"] = {"age": demo.get("age"), "sex": demo.get("sex"),
                              "reported_symptoms": symptoms.get("description")}

    if data.get("final_report"):
        context["final_report"] = data["final_report"]
    analysis = data.get("laboratory_analysis")
    if isinstance(analysis, dict):
        context["laboratory_findings"] = [
            {k: f.get(k) for k in ("test", "value", "unit", "reference_range",
                                   "flag", "severity", "note")}
            for f in analysis.get("findings") or [] if isinstance(f, dict)]
        if analysis.get("out_of_scope_tests"):
            context["out_of_scope_tests"] = analysis["out_of_scope_tests"]
    safety = data.get("safety_screening")
    if isinstance(safety, dict):
        context["safety_screening"] = {"urgency_level": safety.get("urgency_level"),
                                       "red_flags": safety.get("red_flags") or []}
    triage = data.get("triage")
    if isinstance(triage, dict):
        context["route"] = {"route": triage.get("route"), "reason": triage.get("reason")}
    evidence = data.get("retrieved_evidence") or []
    if evidence:
        context["sources"] = [{k: c.get(k) for k in ("source_id", "title", "url")}
                              for c in evidence if isinstance(c, dict)]
    return {k: v for k, v in context.items() if v not in (None, [], {})}


def _serialize(report: Any) -> str:
    if isinstance(report, str):
        return report
    return json.dumps(report, separators=(",", ":"), ensure_ascii=False, default=str)


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------
class FollowUpAgent:
    name = "follow_up_agent"

    def __init__(self, llm: Optional[Any] = None, use_llm: Optional[bool] = None):
        """llm: a LangChain chat model (tests pass a mock); defaults to ChatOllama
        configured for the "follow_up" node. use_llm: defaults to HEALTHASSIST_USE_LLM."""
        self._llm = llm
        self._use_llm = use_llm
        builder = StateGraph(FollowUpState)
        builder.add_node("answer", self._answer)
        builder.add_edge(START, "answer")
        self.graph = builder.compile(checkpointer=InMemorySaver())   # the memory

    # -- graph node ---------------------------------------------------------
    def _get_llm(self):
        if self._llm is None:
            self._llm = _ollama.get_chat_model("follow_up")
        return self._llm

    def _answer(self, state: FollowUpState) -> dict:
        *history, question = state["messages"]
        reply = (FOLLOW_UP_PROMPT | self._get_llm()).invoke(
            {"report": state["report"], "history": history, "question": question.content})
        return {"messages": [reply]}

    # -- helpers ------------------------------------------------------------
    @staticmethod
    def _config(session_id: str) -> dict:
        return {"configurable": {"thread_id": session_id}}

    def _llm_allowed(self) -> bool:
        if self._llm is not None:
            return True          # an explicit model (tests, experiments)
        if self._use_llm is not None:
            return self._use_llm
        return _ollama.llm_enabled()

    def stored_report(self, session_id: str) -> Optional[str]:
        return self.graph.get_state(self._config(session_id)).values.get("report")

    def has_context(self, session_id: str) -> bool:
        return bool(self.stored_report(session_id))

    def _discard(self, session_id: str, known_ids: set) -> None:
        """Remove the messages added by a failed turn, so the conversation does
        not keep a question without an answer."""
        config = self._config(session_id)
        new = [m for m in self.graph.get_state(config).values.get("messages", [])
               if m.id not in known_ids]
        if new:
            self.graph.update_state(config, {"messages": [RemoveMessage(id=m.id) for m in new]},
                                    as_node="answer")

    # -- public -------------------------------------------------------------
    def ask(self, session_id: str, question: str, report: Any = None) -> str:
        """Answer one question; previous turns of `session_id` are remembered.

        `report` (dict or JSON string) is required on the first question of a
        session and optional afterwards: the graph state keeps it."""
        question = (question or "").strip()
        if not question:
            raise FollowUpError("empty_question", "Please type a question.")
        question = question[:MAX_QUESTION_CHARS]

        stored = self.stored_report(session_id)
        new_report = _serialize(report) if report not in (None, "", {}) else None
        if not stored and not new_report:
            raise FollowUpError("missing_context",
                                "There is no report for this conversation yet.")
        if not self._llm_allowed():
            raise FollowUpError("unavailable",
                                "The local language model is disabled (HEALTHASSIST_USE_LLM=0).")

        config = self._config(session_id)
        known = {m.id for m in self.graph.get_state(config).values.get("messages", [])}
        update: Dict[str, Any] = {"messages": [HumanMessage(question)]}
        if new_report and new_report != stored:
            update["report"] = new_report

        try:
            result = self.graph.invoke(update, config=config)
        except Exception as exc:  # noqa: BLE001 - classified below
            self._discard(session_id, known)
            kind = _ollama.classify_llm_error(exc)
            if kind is None:
                raise
            text = ("The local language model is not available. Check that Ollama is "
                    "running and the model is installed." if kind == "unavailable" else
                    "The language model returned an answer that could not be used.")
            raise FollowUpError(kind, text) from exc

        answer = result["messages"][-1].content
        if not isinstance(answer, str) or not answer.strip():
            self._discard(session_id, known)
            raise FollowUpError("failed", "The language model returned an empty answer.")
        return answer.strip()

    def history(self, session_id: str) -> List[Any]:
        """Messages of `session_id` in chronological order."""
        return list(self.graph.get_state(self._config(session_id)).values.get("messages", []))
