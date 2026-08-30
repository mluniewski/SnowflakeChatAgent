from __future__ import annotations

from pathlib import Path

import pytest

from scripts.render_semantic_view_sql import render


def test_render_defaults_to_verification_call(tmp_path: Path) -> None:
    model = tmp_path / "model.yaml"
    model.write_text("name: MODEL\n", encoding="utf-8")

    statement = render(model, "DB.SCHEMA", verify_only=True)

    assert statement.startswith("CALL SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML(")
    assert "'DB.SCHEMA'" in statement
    assert "name: MODEL" in statement
    assert "  TRUE,\n  TRUE\n" in statement


def test_render_create_call_disables_verify_only(tmp_path: Path) -> None:
    model = tmp_path / "model.yaml"
    model.write_text("name: MODEL\n", encoding="utf-8")

    statement = render(model, "DB.SCHEMA", verify_only=False)

    assert "  FALSE,\n  TRUE\n" in statement


def test_render_rejects_dollar_quote_delimiter(tmp_path: Path) -> None:
    model = tmp_path / "model.yaml"
    model.write_text("description: $$unsafe$$\n", encoding="utf-8")

    with pytest.raises(ValueError, match="dollar-quote"):
        render(model, "DB.SCHEMA", verify_only=True)
