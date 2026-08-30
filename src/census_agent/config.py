"""Application configuration with safe, deployment-oriented defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _csv(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True, slots=True)
class AgentConfig:
    """Runtime settings shared by the app and deterministic core."""

    semantic_view: str = "CENSUS_CHAT.SEMANTIC.CENSUS_POPULATION"
    serving_table: str = "CENSUS_CHAT.DATA.POPULATION_CBG_SERVING"
    source_label: str = "SafeGraph US Open Census Data"
    source_period: str = "2016-2020 ACS 5-year estimate"
    supported_release_years: tuple[str, ...] = ("2020",)
    max_question_chars: int = 500
    max_history_messages: int = 12
    max_history_chars: int = 8_000
    analyst_timeout_ms: int = 35_000
    statement_timeout_seconds: int = 15
    outer_deadline_seconds: int = 55
    result_row_limit: int = 200
    max_analyst_requests_per_session: int = 20

    @property
    def allowed_relations(self) -> tuple[str, ...]:
        return (self.semantic_view, self.serving_table)

    @classmethod
    def from_env(cls) -> AgentConfig:
        """Load supported non-secret configuration from environment variables."""

        releases = _csv(os.getenv("CENSUS_SUPPORTED_RELEASE_YEARS", "2020"))
        return cls(
            semantic_view=os.getenv(
                "CENSUS_SEMANTIC_VIEW", "CENSUS_CHAT.SEMANTIC.CENSUS_POPULATION"
            ),
            serving_table=os.getenv(
                "CENSUS_SERVING_TABLE", "CENSUS_CHAT.DATA.POPULATION_CBG_SERVING"
            ),
            source_label=os.getenv("CENSUS_SOURCE_LABEL", "SafeGraph US Open Census Data"),
            source_period=os.getenv("CENSUS_SOURCE_PERIOD", "2016-2020 ACS 5-year estimate"),
            supported_release_years=releases or ("2020",),
            max_question_chars=int(os.getenv("CENSUS_MAX_QUESTION_CHARS", "500")),
            max_history_messages=int(os.getenv("CENSUS_MAX_HISTORY_MESSAGES", "12")),
            max_history_chars=int(os.getenv("CENSUS_MAX_HISTORY_CHARS", "8000")),
            analyst_timeout_ms=int(os.getenv("CENSUS_ANALYST_TIMEOUT_MS", "35000")),
            statement_timeout_seconds=int(os.getenv("CENSUS_STATEMENT_TIMEOUT_SECONDS", "15")),
            outer_deadline_seconds=int(os.getenv("CENSUS_OUTER_DEADLINE_SECONDS", "55")),
            result_row_limit=int(os.getenv("CENSUS_RESULT_ROW_LIMIT", "200")),
            max_analyst_requests_per_session=int(
                os.getenv("CENSUS_MAX_ANALYST_REQUESTS_PER_SESSION", "20")
            ),
        )
