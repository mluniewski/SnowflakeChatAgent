"""Snowpark-backed execution of already validated SQL."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from census_agent.config import AgentConfig
from census_agent.errors import QueryExecutionError, QueryTimeoutError
from census_agent.models import QueryResult


class QueryExecutor(Protocol):
    def execute(self, sql: str, request_id: str) -> QueryResult: ...


class SnowparkQueryExecutor:
    """Execute bounded SQL using the active Streamlit Snowpark session."""

    def __init__(self, session: Any, config: AgentConfig) -> None:
        self._session = session
        self._config = config

    def execute(self, sql: str, request_id: str) -> QueryResult:
        safe_tag = f"census_chat:{request_id[:48]}"
        statement_params = {
            "QUERY_TAG": safe_tag,
            "STATEMENT_TIMEOUT_IN_SECONDS": self._config.statement_timeout_seconds,
        }
        try:
            collected = self._session.sql(sql).collect(statement_params=statement_params)
            query_id_rows = self._session.sql("SELECT LAST_QUERY_ID(-1) AS QUERY_ID").collect()
        except Exception as exc:  # pragma: no cover - live Snowflake boundary
            message = str(exc).lower()
            if "timeout" in message or "timed out" in message or "canceled" in message:
                raise QueryTimeoutError("The Snowflake query timed out") from exc
            raise QueryExecutionError("The Snowflake query failed") from exc

        rows: list[Mapping[str, Any]] = []
        for row in collected:
            if hasattr(row, "as_dict"):
                rows.append(row.as_dict(recursive=True))
            elif isinstance(row, Mapping):
                rows.append(dict(row))
            else:
                rows.append({str(index): value for index, value in enumerate(row)})

        truncated = len(rows) > self._config.result_row_limit
        rows = rows[: self._config.result_row_limit]
        columns = tuple(rows[0].keys()) if rows else ()
        query_id = None
        if query_id_rows:
            first = query_id_rows[0]
            if hasattr(first, "as_dict"):
                query_id = first.as_dict().get("QUERY_ID")
            elif isinstance(first, Mapping):
                query_id = first.get("QUERY_ID")
        return QueryResult(
            columns=columns,
            rows=tuple(rows),
            truncated=truncated,
            query_id=str(query_id) if query_id else None,
        )
