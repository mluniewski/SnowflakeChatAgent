"""Deterministic user-facing formatting grounded in query results."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from census_agent.models import QueryResult


def humanize_column(value: str) -> str:
    return " ".join(part.capitalize() for part in value.strip('"').split("_"))


def format_value(value: Any) -> str:
    if value is None:
        return "not available"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, (float, Decimal)):
        numeric = float(value)
        if abs(numeric) <= 1 and numeric != 0:
            return f"{numeric:.1%}"
        if numeric.is_integer():
            return f"{int(numeric):,}"
        return f"{numeric:,.2f}"
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def format_grounded_result(result: QueryResult) -> str:
    if not result.rows:
        return (
            "I found no matching rows for that interpretation. Check the geography and try "
            "a supported state or county question."
        )

    if len(result.rows) == 1 and len(result.columns) == 1:
        column = result.columns[0]
        return f"**{humanize_column(column)}:** {format_value(result.rows[0].get(column))}"

    if len(result.rows) == 1 and len(result.columns) <= 4:
        values = [
            f"**{humanize_column(column)}:** {format_value(result.rows[0].get(column))}"
            for column in result.columns
        ]
        return "  \n".join(values)

    suffix = " The displayed result is truncated." if result.truncated else ""
    return f"I found {len(result.rows)} grounded result rows.{suffix}"
