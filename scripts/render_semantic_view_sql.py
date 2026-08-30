"""Render the version-controlled Semantic View YAML as a Snowflake CALL statement."""

from __future__ import annotations

import argparse
from pathlib import Path


def render(yaml_path: Path, schema: str, verify_only: bool) -> str:
    yaml_text = yaml_path.read_text(encoding="utf-8")
    if "$$" in yaml_text:
        raise ValueError("Semantic YAML cannot contain the Snowflake dollar-quote delimiter")
    verify = "TRUE" if verify_only else "FALSE"
    return (
        "CALL SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML(\n"
        f"  '{schema}',\n"
        f"  $$\n{yaml_text.rstrip()}\n$$,\n"
        f"  {verify},\n"
        "  TRUE\n"
        ");"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--yaml",
        type=Path,
        default=Path("semantic/census_population.yaml"),
    )
    parser.add_argument("--schema", default="CENSUS_CHAT.SEMANTIC")
    parser.add_argument("--create", action="store_true", help="Create instead of verify only")
    args = parser.parse_args()
    print(render(args.yaml, args.schema, verify_only=not args.create))


if __name__ == "__main__":
    main()
