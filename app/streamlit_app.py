"""Streamlit in Snowflake entry point for the grounded Census chat agent."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import streamlit as st
from snowflake.snowpark.context import get_active_session

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from census_agent.analyst_client import (  # noqa: E402
    CortexAnalystClient,
    SnowflakeInternalAnalystTransport,
)
from census_agent.config import AgentConfig  # noqa: E402
from census_agent.models import AgentReply  # noqa: E402
from census_agent.orchestration import CensusAgent  # noqa: E402
from census_agent.query_executor import SnowparkQueryExecutor  # noqa: E402
from census_agent.sql_policy import SqlPolicy  # noqa: E402

EXAMPLE_QUESTIONS = (
    "Which five states have the largest population estimates?",
    "Compare the population estimates of California and Texas.",
    "Which three counties in New York have the largest population estimates?",
    "What percentage of California's modeled population is female?",
)


def build_agent() -> CensusAgent:
    config = AgentConfig.from_env()
    session = get_active_session()
    analyst = CortexAnalystClient(SnowflakeInternalAnalystTransport(), config)
    executor = SnowparkQueryExecutor(session, config)
    policy = SqlPolicy(config.allowed_relations, config.result_row_limit)
    return CensusAgent(config=config, analyst=analyst, executor=executor, sql_policy=policy)


def initialize_state() -> None:
    if "display_messages" not in st.session_state:
        st.session_state.display_messages = []
    if "analyst_history" not in st.session_state:
        st.session_state.analyst_history = []
    if "analyst_request_count" not in st.session_state:
        st.session_state.analyst_request_count = 0


def reset_conversation() -> None:
    st.session_state.display_messages = []
    st.session_state.analyst_history = []


def result_records(reply: AgentReply) -> list[dict[str, Any]]:
    if not reply.result:
        return []
    return [dict(row) for row in reply.result.rows]


def render_reply(reply: AgentReply) -> None:
    st.markdown(reply.message)
    records = result_records(reply)
    if records:
        st.dataframe(records, use_container_width=True, hide_index=True)
    if reply.source_note:
        st.caption(reply.source_note)
    if reply.suggestions:
        st.markdown("**Try one of these clarifications:**")
        for suggestion in reply.suggestions:
            st.markdown(f"- {suggestion}")

    with st.expander("How this answer was produced"):
        st.caption(
            "The generated SQL was checked against a read-only policy before execution. "
            "The displayed values come from the executed Snowflake result."
        )
        if reply.analyst_text:
            st.markdown("**Cortex Analyst interpretation**")
            for text in reply.analyst_text:
                st.write(text)
        if reply.generated_sql:
            st.markdown("**Validated generated SQL**")
            st.code(reply.generated_sql, language="sql")
        if reply.warnings:
            st.markdown("**Warnings**")
            for warning in reply.warnings:
                st.warning(warning)
        if reply.result and reply.result.query_id:
            st.text(f"Snowflake query ID: {reply.result.query_id}")
        if reply.analyst_request_id:
            st.text(f"Cortex Analyst request ID: {reply.analyst_request_id}")
        st.text(f"Request ID: {reply.request_id}")
        st.text(f"Application time: {reply.elapsed_ms / 1000:.2f}s")


def render_history() -> None:
    for item in st.session_state.display_messages:
        with st.chat_message(item["role"]):
            if item["role"] == "assistant":
                render_reply(item["reply"])
            else:
                st.markdown(item["content"])


def append_analyst_history(question: str, reply: AgentReply) -> None:
    if not reply.analyst_history_content:
        return
    st.session_state.analyst_history.extend(
        [
            {"role": "user", "content": [{"type": "text", "text": question}]},
            {"role": "analyst", "content": list(reply.analyst_history_content)},
        ]
    )


def main() -> None:
    st.set_page_config(
        page_title="US Census Population Agent",
        page_icon="📊",
        layout="centered",
    )
    initialize_state()
    config = AgentConfig.from_env()

    st.title("US Census Population Agent")
    st.write(
        "Ask grounded questions about the modeled US population estimates. "
        "Answers are generated from Snowflake query results, not model memory."
    )
    st.info(
        f"Coverage: {config.source_period}. Supported geographies are the United States, "
        "states, counties with state context, and exact modeled Census Block Groups."
    )

    with st.sidebar:
        st.header("Example questions")
        pending_prompt = None
        for index, example in enumerate(EXAMPLE_QUESTIONS):
            if st.button(example, key=f"example_{index}", use_container_width=True):
                pending_prompt = example
        st.divider()
        if st.button("New conversation", use_container_width=True):
            reset_conversation()
            st.rerun()
        st.caption(
            "This app does not provide live population, forecasts, ZIP-code results, or "
            "unverified city rollups."
        )
        remaining = max(
            0,
            config.max_analyst_requests_per_session - st.session_state.analyst_request_count,
        )
        st.caption(f"Session request allowance remaining: {remaining}")

    render_history()
    prompt = pending_prompt or st.chat_input("Ask a US population question")
    if not prompt:
        return

    st.session_state.display_messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    if st.session_state.analyst_request_count >= config.max_analyst_requests_per_session:
        reply = AgentReply(
            message=(
                "This browser session has reached its bounded request allowance. Start a new "
                "browser session later if you need to continue evaluating the application."
            ),
            request_id="session-limit",
        )
        with st.chat_message("assistant"):
            render_reply(reply)
    else:
        st.session_state.analyst_request_count += 1
        try:
            agent = build_agent()
            with st.chat_message("assistant"):
                with st.spinner("Interpreting and querying the Census data..."):
                    reply = agent.answer(prompt, st.session_state.analyst_history)
                render_reply(reply)
        except Exception:
            # The core maps expected failures. This final boundary prevents configuration
            # mistakes from exposing a stack trace to reviewers.
            reply = AgentReply(
                message=(
                    "The Census application is temporarily unavailable because its Snowflake "
                    "runtime could not be initialized. Please retry later."
                ),
                request_id="startup-error",
            )
            with st.chat_message("assistant"):
                render_reply(reply)

    st.session_state.display_messages.append({"role": "assistant", "reply": reply})
    append_analyst_history(prompt, reply)


if __name__ == "__main__":
    main()
