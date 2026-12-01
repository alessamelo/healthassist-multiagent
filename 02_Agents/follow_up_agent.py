"""
Follow-up Agent (R6: conversation memory).

After the report is ready the user can ask questions such as
"What is ALT?" or "Why is my case routine?". The agent remembers the
previous turns of the same session, so "and the other value?" also works.

Memory uses LangGraph's built-in persistence: a one-node graph whose
checkpointer (InMemorySaver) stores the message list of every thread_id.

    START -> answer -> END        state = {messages, report}
    answer: FOLLOW_UP_PROMPT | llm
"""

from __future__ import annotations

import importlib
import json
from typing import Any, Dict, Optional

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph

_ollama = importlib.import_module("05_Services.ollama_service")
FOLLOW_UP_PROMPT = importlib.import_module("02_Agents.prompts").FOLLOW_UP_PROMPT


class FollowUpState(MessagesState):
    """`messages` (from MessagesState) is appended to on every turn, not replaced."""
    report: str


class FollowUpAgent:
    name = "follow_up_agent"

    def __init__(self, llm: Optional[Any] = None):
        self._llm = llm
        builder = StateGraph(FollowUpState)
        builder.add_node("answer", self._answer)
        builder.add_edge(START, "answer")
        self.graph = builder.compile(checkpointer=InMemorySaver())   # the memory

    def _answer(self, state: FollowUpState) -> dict:
        llm = self._llm or _ollama.get_chat_model("follow_up")
        *history, question = state["messages"]
        reply = (FOLLOW_UP_PROMPT | llm).invoke(
            {"report": state["report"], "history": history, "question": question.content})
        return {"messages": [reply]}

    def ask(self, session_id: str, question: str, report: Dict[str, Any]) -> str:
        """Answer one question; previous turns of `session_id` are remembered."""
        result = self.graph.invoke(
            {"messages": [HumanMessage(question)],
             "report": json.dumps(report, indent=1, default=str)},
            config={"configurable": {"thread_id": session_id}})
        return result["messages"][-1].content

    def history(self, session_id: str) -> list:
        state = self.graph.get_state({"configurable": {"thread_id": session_id}})
        return state.values.get("messages", [])
