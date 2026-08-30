from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import pytest

from census_agent.config import AgentConfig
from census_agent.errors import QueryExecutionError, QueryTimeoutError
from census_agent.query_executor import SnowparkQueryExecutor


@dataclass
class FakeRow:
    values: Mapping[str, Any]

    def as_dict(self, recursive: bool = False) -> dict[str, Any]:
        return dict(self.values)


class FakeDataFrame:
    def __init__(self, session: FakeSession, rows: list[Any] | Exception) -> None:
        self.session = session
        self.rows = rows

    def collect(self, statement_params: Mapping[str, Any] | None = None) -> list[Any]:
        self.session.statement_params.append(statement_params)
        if isinstance(self.rows, Exception):
            raise self.rows
        return self.rows


class FakeSession:
    def __init__(self, responses: list[list[Any] | Exception]) -> None:
        self.responses = iter(responses)
        self.statements: list[str] = []
        self.statement_params: list[Mapping[str, Any] | None] = []

    def sql(self, statement: str) -> FakeDataFrame:
        self.statements.append(statement)
        return FakeDataFrame(self, next(self.responses))


def test_executor_configures_session_limits_and_returns_bounded_rows() -> None:
    config = AgentConfig(result_row_limit=2)
    session = FakeSession(
        [
            [FakeRow({"STATE_NAME": "California"}), FakeRow({"STATE_NAME": "Texas"}), {"x": 3}],
            [FakeRow({"QUERY_ID": "01abc"})],
        ]
    )
    executor = SnowparkQueryExecutor(session, config)

    result = executor.execute("SELECT STATE_NAME FROM allowed", "request-123")

    assert result.columns == ("STATE_NAME",)
    assert result.rows == ({"STATE_NAME": "California"}, {"STATE_NAME": "Texas"})
    assert result.truncated is True
    assert result.query_id == "01abc"
    assert session.statements[0] == "SELECT STATE_NAME FROM allowed"
    assert session.statement_params[0] == {
        "QUERY_TAG": "census_chat:request-123",
        "STATEMENT_TIMEOUT_IN_SECONDS": 15,
    }


def test_executor_accepts_mapping_and_tuple_rows() -> None:
    session = FakeSession([[{"VALUE": 1}, (2, 3)], []])
    executor = SnowparkQueryExecutor(session, AgentConfig())

    result = executor.execute("SELECT VALUE FROM allowed", "request")

    assert result.rows == ({"VALUE": 1}, {"0": 2, "1": 3})
    assert result.query_id is None


def test_executor_maps_timeout_error() -> None:
    session = FakeSession([RuntimeError("statement timed out")])
    executor = SnowparkQueryExecutor(session, AgentConfig())

    with pytest.raises(QueryTimeoutError):
        executor.execute("SELECT VALUE FROM allowed", "request")


def test_executor_maps_other_query_error() -> None:
    session = FakeSession([RuntimeError("warehouse unavailable")])
    executor = SnowparkQueryExecutor(session, AgentConfig())

    with pytest.raises(QueryExecutionError):
        executor.execute("SELECT VALUE FROM allowed", "request")


def test_executor_maps_statement_parameter_error() -> None:
    session = FakeSession([RuntimeError("not authorized")])
    executor = SnowparkQueryExecutor(session, AgentConfig())

    with pytest.raises(QueryExecutionError):
        executor.execute("SELECT VALUE FROM allowed", "request")
