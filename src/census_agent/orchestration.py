"""Application service coordinating guardrails, Analyst, SQL policy, and execution."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from census_agent.config import AgentConfig
from census_agent.errors import (
    AnalystResponseError,
    AnalystUnavailableError,
    QueryExecutionError,
    QueryTimeoutError,
    SqlPolicyError,
)
from census_agent.guardrails import evaluate_question
from census_agent.models import AgentReply, AnalystResponse
from census_agent.query_executor import QueryExecutor
from census_agent.response_formatter import format_grounded_result
from census_agent.sql_policy import SqlPolicy


class AnalystClient(Protocol):
    def ask(
        self,
        question: str,
        history: Sequence[Mapping[str, Any]],
    ) -> AnalystResponse: ...


@dataclass(slots=True)
class CensusAgent:
    config: AgentConfig
    analyst: AnalystClient
    executor: QueryExecutor
    sql_policy: SqlPolicy

    def answer(
        self,
        question: str,
        analyst_history: Sequence[Mapping[str, Any]],
    ) -> AgentReply:
        started = time.monotonic()
        request_id = uuid.uuid4().hex
        decision = evaluate_question(question, analyst_history, self.config)
        if not decision.should_call_analyst:
            return self._reply(
                message=decision.message or "Please clarify your Census question.",
                request_id=request_id,
                started=started,
            )

        normalized_question = decision.normalized_question or question.strip()
        try:
            analyst_response = self.analyst.ask(normalized_question, analyst_history)
        except (AnalystUnavailableError, AnalystResponseError):
            return self._reply(
                message=(
                    "The Census analysis service is temporarily unavailable. Please retry in "
                    "a moment; your existing conversation has been kept."
                ),
                request_id=request_id,
                started=started,
            )

        if not analyst_response.sql:
            if analyst_response.suggestions:
                message = "I need a little more detail before querying the data."
            else:
                message = (
                    "I could not map that question to the supported Census data. Try a state "
                    "population, county ranking, comparison, or demographic-share question."
                )
            return self._reply(
                message=message,
                request_id=request_id,
                started=started,
                suggestions=analyst_response.suggestions,
                warnings=analyst_response.warnings,
                analyst_history_content=analyst_response.history_content(),
                analyst_request_id=analyst_response.request_id,
            )

        try:
            policy_result = self.sql_policy.validate(analyst_response.sql)
        except SqlPolicyError:
            return self._reply(
                message=(
                    "I could not safely execute the generated query. Please rephrase the "
                    "question or choose one of the supported examples."
                ),
                request_id=request_id,
                started=started,
                analyst_text=analyst_response.text,
                warnings=analyst_response.warnings,
                analyst_history_content=analyst_response.history_content(),
                analyst_request_id=analyst_response.request_id,
            )

        elapsed_seconds = time.monotonic() - started
        query_budget_seconds = self.config.statement_timeout_seconds + 2
        if elapsed_seconds + query_budget_seconds >= self.config.outer_deadline_seconds:
            return self._reply(
                message=(
                    "The Census interpretation used the available response-time budget before a "
                    "safe data query could run. Please retry or narrow the question."
                ),
                request_id=request_id,
                started=started,
                generated_sql=policy_result.original_sql,
                analyst_text=analyst_response.text,
                warnings=analyst_response.warnings,
                analyst_history_content=analyst_response.history_content(),
                analyst_request_id=analyst_response.request_id,
            )

        try:
            result = self.executor.execute(policy_result.executable_sql, request_id)
        except QueryTimeoutError:
            return self._reply(
                message=(
                    "The Census query took too long. Please narrow the geography or request "
                    "fewer ranked results."
                ),
                request_id=request_id,
                started=started,
                generated_sql=policy_result.original_sql,
                analyst_text=analyst_response.text,
                warnings=analyst_response.warnings,
                analyst_history_content=analyst_response.history_content(),
                analyst_request_id=analyst_response.request_id,
            )
        except QueryExecutionError:
            return self._reply(
                message=(
                    "Snowflake could not complete that Census query. Please retry or rephrase "
                    "the question."
                ),
                request_id=request_id,
                started=started,
                generated_sql=policy_result.original_sql,
                analyst_text=analyst_response.text,
                warnings=analyst_response.warnings,
                analyst_history_content=analyst_response.history_content(),
                analyst_request_id=analyst_response.request_id,
            )

        source_note = f"Source: {self.config.source_label}; {self.config.source_period}."
        message = format_grounded_result(result)
        return self._reply(
            message=message,
            request_id=request_id,
            started=started,
            suggestions=analyst_response.suggestions,
            result=result,
            generated_sql=policy_result.original_sql,
            analyst_text=analyst_response.text,
            warnings=analyst_response.warnings,
            source_note=source_note,
            analyst_history_content=self._grounded_history_content(analyst_response, result),
            analyst_request_id=analyst_response.request_id,
        )

    @staticmethod
    def _grounded_history_content(
        analyst_response: AnalystResponse,
        result: Any,
    ) -> tuple[Mapping[str, Any], ...]:
        """Keep a small executed-result summary so multi-turn references stay grounded."""

        content = list(analyst_response.history_content())
        rows = list(result.rows[:10]) if result else []
        if rows:
            serialized = json.dumps(rows, default=str, separators=(",", ":"))
            if len(serialized) > 2_000:
                serialized = serialized[:1_997] + "..."
            content.append(
                {
                    "type": "text",
                    "text": f"Executed Snowflake result rows (bounded): {serialized}",
                }
            )
        return tuple(content)

    @staticmethod
    def _reply(
        *,
        message: str,
        request_id: str,
        started: float,
        suggestions: tuple[str, ...] = (),
        result: Any = None,
        generated_sql: str | None = None,
        analyst_text: tuple[str, ...] = (),
        warnings: tuple[str, ...] = (),
        source_note: str | None = None,
        analyst_history_content: tuple[Mapping[str, Any], ...] = (),
        analyst_request_id: str | None = None,
    ) -> AgentReply:
        return AgentReply(
            message=message,
            request_id=request_id,
            analyst_request_id=analyst_request_id,
            suggestions=suggestions,
            result=result,
            generated_sql=generated_sql,
            analyst_text=analyst_text,
            warnings=warnings,
            source_note=source_note,
            elapsed_ms=int((time.monotonic() - started) * 1000),
            analyst_history_content=analyst_history_content,
        )
