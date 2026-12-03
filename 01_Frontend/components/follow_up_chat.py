"""
Follow-up chat shown below the clinical report (conversation memory, R6).

Reuses the existing FollowUpAgent (02_Agents/follow_up_agent.py) and its
LangGraph InMemorySaver through services/follow_up_client.py:
  - one agent instance per Streamlit process (st.cache_resource),
  - one thread_id per browser session and report (st.session_state),
  - the chat history is read back from the checkpointer on every rerun,
    so messages are shown once and in chronological order.
"""

from __future__ import annotations

from html import escape

import streamlit as st

from components.ui import callout, html, icon
from services import follow_up_client as client

ERROR_KEY = "ha_followup_error"
USER_AVATAR = ":material/person:"
ASSISTANT_AVATAR = ":material/clinical_notes:"


@st.cache_resource(show_spinner=False)
def _shared_agent():
    """The single FollowUpAgent (and InMemorySaver) of this server process.
    Conversations are separated by thread_id, not by agent instance."""
    return client.create_agent()


def _header() -> None:
    html(f"""
        <div class="ha-report-head">
            <div class="ha-report-head-left">
                {icon("agents", "ha-report-icon")}
                <h3 class="ha-report-title" id="ha-followup">Ask a Follow-up Question</h3>
            </div>
            <span class="ha-badge ha-badge-agent">AI-generated interpretation</span>
        </div>
        <p class="ha-followup-desc">Ask about the values, sources or recommendations
        in this report. The assistant answers using this report and the previous
        questions of this conversation. It does not diagnose or prescribe.</p>
    """)


def render_follow_up_chat(result, report_id: str) -> None:
    with st.container(key="ha_report_followup"):
        _header()

        try:
            agent = _shared_agent()
        except Exception as exc:  # noqa: BLE001 - backend missing or broken
            callout(escape(f"The follow-up assistant could not be loaded: "
                           f"{type(exc).__name__}: {exc}"),
                    kind="warning", title="Follow-up questions unavailable")
            return

        if not client.report_context(result).get("final_report"):
            st.caption("Follow-up questions are available only after a report "
                       "has been generated.")
            return

        thread_id = client.conversation_thread(st.session_state, report_id)

        history = client.history_for_display(agent, thread_id)
        if not history:
            st.caption("No questions yet. Example: \"What does a high creatinine "
                       "value mean?\"")
        for message in history:
            avatar = USER_AVATAR if message["role"] == "user" else ASSISTANT_AVATAR
            with st.chat_message(message["role"], avatar=avatar):
                st.markdown(message["content"])

        error = st.session_state.pop(ERROR_KEY, None)
        if error:
            callout(escape(error), kind="warning",
                    title="A response could not be generated")

        html('<p class="ha-followup-note">Conversation memory is kept only while '
             'the application is running; it is lost when the app restarts.</p>')
        question = st.chat_input("Ask a question about this report",
                                 key="ha_followup_input", max_chars=1000)
        if question is None:
            return

        if not question.strip():
            st.session_state[ERROR_KEY] = "Please type a question before sending it."
            st.rerun()

        with st.chat_message("user", avatar=USER_AVATAR):
            st.markdown(question.strip())
        with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
            with st.spinner("Generating a response..."):
                _, error = client.ask_follow_up(agent, thread_id, question, result)
        if error:
            st.session_state[ERROR_KEY] = error
        # Redraw from the stored conversation (no duplicated messages).
        st.rerun()
