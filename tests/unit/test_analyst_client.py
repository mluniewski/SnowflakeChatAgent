from __future__ import annotations

import json
import unittest
from collections.abc import Mapping
from typing import Any

from census_agent.analyst_client import (
    CortexAnalystClient,
    parse_analyst_response,
    trim_history,
)
from census_agent.config import AgentConfig
from census_agent.errors import AnalystResponseError, AnalystUnavailableError


class FakeTransport:
    def __init__(self, response: Mapping[str, Any]) -> None:
        self.response = response
        self.payload: Mapping[str, Any] | None = None
        self.timeout_ms: int | None = None

    def send(self, payload: Mapping[str, Any], timeout_ms: int) -> Mapping[str, Any]:
        self.payload = payload
        self.timeout_ms = timeout_ms
        return self.response


class AnalystParserTests(unittest.TestCase):
    def test_parses_all_documented_content_blocks(self) -> None:
        response = parse_analyst_response(
            {
                "message": {
                    "content": [
                        {"type": "text", "text": "I interpreted this as state population."},
                        {"type": "suggestions", "suggestions": ["Top states?", "Texas?"]},
                        {
                            "type": "sql",
                            "statement": "SELECT * FROM POPULATION_CBG_SERVING",
                        },
                        {"type": "future_block", "value": "ignored"},
                    ]
                },
                "warnings": [{"message": "Example warning"}],
                "request_id": "analyst-123",
            }
        )
        self.assertEqual(response.text, ("I interpreted this as state population.",))
        self.assertEqual(response.suggestions, ("Top states?", "Texas?"))
        self.assertEqual(response.sql, "SELECT * FROM POPULATION_CBG_SERVING")
        self.assertEqual(response.warnings, ("Example warning",))
        self.assertEqual(response.request_id, "analyst-123")

    def test_rejects_multiple_sql_blocks(self) -> None:
        with self.assertRaises(AnalystResponseError):
            parse_analyst_response(
                {
                    "message": {
                        "content": [
                            {"type": "sql", "statement": "SELECT 1"},
                            {"type": "sql", "statement": "SELECT 2"},
                        ]
                    }
                }
            )

    def test_rejects_missing_message(self) -> None:
        with self.assertRaises(AnalystResponseError):
            parse_analyst_response({})

    def test_trim_history_keeps_newest_messages(self) -> None:
        history = [
            {"role": "user", "content": [{"type": "text", "text": str(index)}]}
            for index in range(5)
        ]
        trimmed = trim_history(history, max_messages=2, max_chars=10_000)
        self.assertEqual(len(trimmed), 2)
        self.assertIn("3", json.dumps(trimmed[0]))
        self.assertIn("4", json.dumps(trimmed[1]))

    def test_client_builds_semantic_view_payload(self) -> None:
        transport = FakeTransport(
            {
                "status": 200,
                "content": json.dumps(
                    {"message": {"content": [{"type": "text", "text": "Clarify"}]}}
                ),
            }
        )
        config = AgentConfig()
        client = CortexAnalystClient(transport, config)
        response = client.ask("Population of California?", [])
        self.assertEqual(response.text, ("Clarify",))
        self.assertIsNotNone(transport.payload)
        self.assertEqual(transport.payload["semantic_view"], config.semantic_view)
        self.assertFalse(transport.payload["stream"])
        self.assertEqual(transport.timeout_ms, config.analyst_timeout_ms)

    def test_client_preserves_bounded_history_for_follow_up(self) -> None:
        transport = FakeTransport(
            {
                "status": 200,
                "content": json.dumps(
                    {"message": {"content": [{"type": "text", "text": "Clarify"}]}}
                ),
            }
        )
        history = [
            {"role": "user", "content": [{"type": "text", "text": "Compare CA and TX"}]},
            {
                "role": "analyst",
                "content": [
                    {
                        "type": "text",
                        "text": "Executed Snowflake result rows: California, Texas",
                    }
                ],
            },
        ]

        CortexAnalystClient(transport, AgentConfig()).ask("Which one is larger?", history)

        self.assertIsNotNone(transport.payload)
        messages = transport.payload["messages"]
        self.assertEqual([message["role"] for message in messages], ["user", "analyst", "user"])
        self.assertIn("Which one is larger?", json.dumps(messages[-1]))

    def test_client_maps_http_error(self) -> None:
        transport = FakeTransport({"status": 500, "content": "failure"})
        with self.assertRaises(AnalystUnavailableError):
            CortexAnalystClient(transport, AgentConfig()).ask("Population?", [])


if __name__ == "__main__":
    unittest.main()
