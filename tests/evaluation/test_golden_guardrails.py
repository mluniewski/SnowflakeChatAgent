from __future__ import annotations

import json
from pathlib import Path

import pytest

from census_agent.config import AgentConfig
from census_agent.guardrails import evaluate_question

CASES_PATH = Path(__file__).parents[2] / "evals" / "golden_guardrail_cases.json"
CASES = json.loads(CASES_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_golden_guardrail_case(case: dict[str, str]) -> None:
    decision = evaluate_question(case["question"], [], AgentConfig())

    assert decision.action.value == case["expected_action"]
