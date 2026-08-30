"""Dependency-free data models for the agent core."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class GuardrailAction(StrEnum):
    ALLOW = "allow"
    CLARIFY = "clarify"
    REFUSE = "refuse"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True, slots=True)
class GuardrailDecision:
    action: GuardrailAction
    message: str | None = None
    normalized_question: str | None = None

    @property
    def should_call_analyst(self) -> bool:
        return self.action is GuardrailAction.ALLOW


@dataclass(frozen=True, slots=True)
class AnalystResponse:
    text: tuple[str, ...] = ()
    suggestions: tuple[str, ...] = ()
    sql: str | None = None
    warnings: tuple[str, ...] = ()
    request_id: str | None = None
    response_metadata: Mapping[str, Any] = field(default_factory=dict)

    def history_content(self) -> tuple[Mapping[str, Any], ...]:
        content: list[Mapping[str, Any]] = [
            {"type": "text", "text": value} for value in self.text if value.strip()
        ]
        if self.sql:
            content.append({"type": "sql", "statement": self.sql})
        if not content and self.suggestions:
            content.append(
                {
                    "type": "text",
                    "text": "Suggested questions: " + "; ".join(self.suggestions),
                }
            )
        return tuple(content)


@dataclass(frozen=True, slots=True)
class SqlPolicyResult:
    original_sql: str
    executable_sql: str
    relations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QueryResult:
    columns: tuple[str, ...]
    rows: tuple[Mapping[str, Any], ...]
    truncated: bool = False
    query_id: str | None = None


@dataclass(frozen=True, slots=True)
class AgentReply:
    message: str
    request_id: str
    analyst_request_id: str | None = None
    suggestions: tuple[str, ...] = ()
    result: QueryResult | None = None
    generated_sql: str | None = None
    analyst_text: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    source_note: str | None = None
    elapsed_ms: int = 0
    analyst_history_content: tuple[Mapping[str, Any], ...] = ()
