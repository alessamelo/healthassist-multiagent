"""
Bridge between the report view and the existing Follow-up Agent (R6).

This module adds NO new memory: it reuses
02_Agents/follow_up_agent.FollowUpAgent and its LangGraph InMemorySaver.
It only:
  1. loads the agent class from the backend,
  2. keeps one conversation id (thread_id) per user session and report,
  3. sends questions to the agent and turns its errors into user messages,
  4. reads the stored conversation back for display.

The agent instance itself is created once per Streamlit server process
(components/follow_up_chat.py, st.cache_resource); conversations are isolated
by thread_id. Memory lives in RAM and is lost when the app restarts.
"""

from __future__ import annotations

import importlib
import sys
import uuid
from typing import Any, List, MutableMapping, Optional, Tuple

import config

FOLLOW_UP_KEY = "ha_followup"
FOLLOW_UP_MODULE = "02_Agents.follow_up_agent"

GENERIC_ERROR = ("The follow-up assistant could not generate a response. "
                 "Please try again in a moment.")


def load_follow_up_module():
    """Import 02_Agents.follow_up_agent (numbered folder -> importlib)."""
    root = str(config.PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    return importlib.import_module(FOLLOW_UP_MODULE)


def create_agent():
    """A new FollowUpAgent (with its own InMemorySaver). Call it ONCE per
    process: the frontend wraps it in st.cache_resource."""
    return load_follow_up_module().FollowUpAgent()


# ---------------------------------------------------------------------------
# Conversation id
# ---------------------------------------------------------------------------
def conversation_thread(session_state: MutableMapping, report_id: str) -> str:
    """Return the thread_id of this user session for this report.

    The id is stored in `session_state` (st.session_state), so it survives
    Streamlit reruns. A different report (new assessment or resubmission)
    starts a new conversation; another browser session has its own
    session_state and therefore its own thread_id."""
    current = session_state.get(FOLLOW_UP_KEY)
    if not isinstance(current, dict) or current.get("report_id") != report_id:
        current = {"report_id": report_id, "thread_id": uuid.uuid4().hex}
        session_state[FOLLOW_UP_KEY] = current
    return current["thread_id"]


# ---------------------------------------------------------------------------
# Questions and history
# ---------------------------------------------------------------------------
def report_context(result: Any) -> dict:
    """Compact report context built only from the workflow output."""
    return load_follow_up_module().build_report_context(result)


def ask_follow_up(agent, thread_id: str, question: str,
                  result: Any) -> Tuple[Optional[str], Optional[str]]:
    """Send one question. Returns (answer, None) or (None, error_message).

    The report context is sent only with the first question of the thread;
    afterwards the agent's graph state already holds it."""
    module = load_follow_up_module()
    question = (question or "").strip()
    if not question:
        return None, "Please type a question before sending it."

    context = None
    if not agent.has_context(thread_id):
        context = module.build_report_context(result)
        if not context.get("final_report"):
            return None, ("Follow-up questions are available only after a report "
                          "has been generated.")
    try:
        return agent.ask(thread_id, question, context), None
    except module.FollowUpError as exc:
        return None, exc.message
    except Exception:  # noqa: BLE001 - never break the report page
        return None, GENERIC_ERROR


def history_for_display(agent, thread_id: str) -> List[dict]:
    """Stored messages as [{"role": "user"|"assistant", "content": str}],
    in chronological order. The checkpointer is the single source of truth,
    so reruns never duplicate messages."""
    messages = []
    for message in agent.history(thread_id):
        role = "user" if getattr(message, "type", "") == "human" else "assistant"
        content = message.content if isinstance(message.content, str) else str(message.content)
        messages.append({"role": role, "content": content})
    return messages
