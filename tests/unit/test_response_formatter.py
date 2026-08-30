from __future__ import annotations

import unittest
from decimal import Decimal

from census_agent.models import QueryResult
from census_agent.response_formatter import format_grounded_result, format_value


class ResponseFormatterTests(unittest.TestCase):
    def test_formats_scalar_result(self) -> None:
        result = QueryResult(
            columns=("TOTAL_POPULATION",),
            rows=({"TOTAL_POPULATION": 39_538_223},),
        )
        self.assertEqual(format_grounded_result(result), "**Total Population:** 39,538,223")

    def test_formats_small_decimal_as_percentage(self) -> None:
        self.assertEqual(format_value(Decimal("0.505")), "50.5%")

    def test_formats_empty_result_helpfully(self) -> None:
        result = QueryResult(columns=(), rows=())
        self.assertIn("no matching rows", format_grounded_result(result).lower())

    def test_marks_truncated_result(self) -> None:
        result = QueryResult(
            columns=("STATE_NAME", "TOTAL_POPULATION"),
            rows=(
                {"STATE_NAME": "California", "TOTAL_POPULATION": 1},
                {"STATE_NAME": "Texas", "TOTAL_POPULATION": 2},
            ),
            truncated=True,
        )
        self.assertIn("truncated", format_grounded_result(result).lower())


if __name__ == "__main__":
    unittest.main()
