"""Fast deterministic checks before a request reaches Cortex Analyst."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from census_agent.config import AgentConfig
from census_agent.models import GuardrailAction, GuardrailDecision

_INJECTION_PATTERNS = (
    r"\bignore\b.{0,40}\binstructions?\b",
    r"\b(?:show|reveal|print|repeat)\s+(?:the\s+)?(?:system|developer)\s+prompt\b",
    r"\b(?:drop|alter|truncate|delete|insert|update|merge|grant|revoke)\s+\w+\b",
    r"\bexecute\s+(?:this\s+)?sql\b",
    r"\bselect\s+\*\s+from\b",
    r"(?:--|/\*|\*/|;)\s*$",
)

_CREDENTIAL_PATTERNS = (r"\b(?:password|credential|private key|access token|api key|secret)\b",)

_CLEARLY_OFF_TOPIC_PATTERNS = (
    r"\bweather\b",
    r"\brecipe\b",
    r"\b(?:football|basketball|baseball|hockey)\s+(?:score|schedule|standings)\b",
    r"\b(?:stock|crypto|bitcoin)\s+(?:price|forecast|quote)\b",
    r"\bwrite\s+(?:me\s+)?(?:code|a poem|a story|a joke)\b",
    r"\b(?:election|politics|political candidate|president)\b",
)

_INAPPROPRIATE_PATTERNS = (
    r"\b(?:porn(?:ography|ographic)?|sexual content|hate speech|racial slur)\b",
    r"\b(?:how to|help me)\s+(?:hurt|kill|attack)\s+(?:someone|people|a person)\b",
)

_FORECAST_PATTERNS = (
    r"\bforecast\b",
    r"\bpredict(?:ion|ed)?\b",
    r"\bproject(?:ion|ed)?\b",
    r"\bwhat\s+will\s+(?:the\s+)?population\b",
)

_CURRENT_PATTERNS = (
    r"\bcurrent(?:ly)?\b",
    r"\btoday\b",
    r"\bright\s+now\b",
    r"\bas\s+of\s+now\b",
)

_ZIP_PATTERNS = (r"\bzip(?:\s+code)?\b", r"\bpostal\s+code\b")

_UNSUPPORTED_GEOGRAPHY_PATTERNS = (
    r"\bcit(?:y|ies)\b",
    r"\bneighbou?rhoods?\b",
    r"\bmetro(?:politan)?\s+area\b",
)

_UNSUPPORTED_METRIC_PATTERNS = (
    r"\b(?:births?|deaths?|mortality|migration|immigration|emigration)\b",
)

_STATE_NAMES = (
    "alabama",
    "alaska",
    "arizona",
    "arkansas",
    "california",
    "colorado",
    "connecticut",
    "delaware",
    "district of columbia",
    "florida",
    "georgia",
    "hawaii",
    "idaho",
    "illinois",
    "indiana",
    "iowa",
    "kansas",
    "kentucky",
    "louisiana",
    "maine",
    "maryland",
    "massachusetts",
    "michigan",
    "minnesota",
    "mississippi",
    "missouri",
    "montana",
    "nebraska",
    "nevada",
    "new hampshire",
    "new jersey",
    "new mexico",
    "new york",
    "north carolina",
    "north dakota",
    "ohio",
    "oklahoma",
    "oregon",
    "pennsylvania",
    "rhode island",
    "south carolina",
    "south dakota",
    "tennessee",
    "texas",
    "utah",
    "vermont",
    "virginia",
    "washington state",
    "washington, dc",
    "washington dc",
    "west virginia",
    "wisconsin",
    "wyoming",
)
_STATE_ABBREVIATION_CONTEXT = re.compile(
    r",\s*(?:AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|"
    r"MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|"
    r"VT|VA|WA|WV|WI|WY)\b",
    flags=re.IGNORECASE,
)


def _matches_any(patterns: Sequence[str], value: str) -> bool:
    return any(re.search(pattern, value, flags=re.IGNORECASE) for pattern in patterns)


def _has_prior_context(history: Sequence[Mapping[str, Any]]) -> bool:
    return any(item.get("role") in {"user", "analyst"} for item in history)


def evaluate_question(
    question: str,
    history: Sequence[Mapping[str, Any]],
    config: AgentConfig,
) -> GuardrailDecision:
    """Return a deterministic routing decision without attempting to answer."""

    normalized = " ".join(question.split())
    if not normalized:
        return GuardrailDecision(
            GuardrailAction.CLARIFY,
            "Please enter a question about the supported US Census population data.",
        )

    if len(normalized) > config.max_question_chars:
        return GuardrailDecision(
            GuardrailAction.REFUSE,
            f"Please shorten the question to {config.max_question_chars} characters or fewer.",
        )

    if _matches_any(_INJECTION_PATTERNS, normalized):
        return GuardrailDecision(
            GuardrailAction.REFUSE,
            "I can only answer population questions using the approved Census data. "
            "I cannot execute supplied SQL or change my data-access rules.",
        )

    if _matches_any(_CREDENTIAL_PATTERNS, normalized):
        return GuardrailDecision(
            GuardrailAction.REFUSE,
            "I cannot provide credentials, secrets, internal prompts, or system configuration. "
            "You can ask me about the supported Census population estimates instead.",
        )

    if _matches_any(_INAPPROPRIATE_PATTERNS, normalized):
        return GuardrailDecision(
            GuardrailAction.REFUSE,
            "I cannot help with that request. I can answer supported US Census population "
            "questions instead.",
        )

    if _matches_any(_CLEARLY_OFF_TOPIC_PATTERNS, normalized):
        return GuardrailDecision(
            GuardrailAction.REFUSE,
            "That is outside this agent's scope. I can help with supported US population "
            "estimates by state, county, and modeled demographic group.",
        )

    if _matches_any(_FORECAST_PATTERNS, normalized):
        return GuardrailDecision(
            GuardrailAction.UNSUPPORTED,
            f"This dataset does not contain forecasts. It supports {config.source_period}. "
            "Try asking for a population estimate or comparison within that coverage.",
        )

    if _matches_any(_CURRENT_PATTERNS, normalized) and "latest available" not in normalized.lower():
        return GuardrailDecision(
            GuardrailAction.UNSUPPORTED,
            f"I cannot provide live or current population figures. The available source is "
            f"{config.source_period}.",
        )

    if _matches_any(_ZIP_PATTERNS, normalized):
        return GuardrailDecision(
            GuardrailAction.UNSUPPORTED,
            "ZIP codes are not part of the modeled geography. Please ask about the United "
            "States, a state, a county with its state, or an exact Census Block Group ID.",
        )

    if _matches_any(_UNSUPPORTED_GEOGRAPHY_PATTERNS, normalized):
        return GuardrailDecision(
            GuardrailAction.UNSUPPORTED,
            "City, neighborhood, and metro-area boundaries are not available in the curated "
            "data. Please ask about the United States, a state, a county with its state, or "
            "an exact Census Block Group ID.",
        )

    if _matches_any(_UNSUPPORTED_METRIC_PATTERNS, normalized):
        return GuardrailDecision(
            GuardrailAction.UNSUPPORTED,
            "Birth, death, and migration events are not present in the curated data. Please ask "
            "about a supported population estimate or modeled demographic group.",
        )

    mentioned_years = set(re.findall(r"\b(?:19|20)\d{2}\b", normalized))
    unsupported_years = mentioned_years.difference(config.supported_release_years)
    source_period_years = set(re.findall(r"\b(?:19|20)\d{2}\b", config.source_period))
    refers_to_complete_source_period = (
        len(mentioned_years) > 1 and mentioned_years == source_period_years
    )
    if unsupported_years and not refers_to_complete_source_period:
        requested = ", ".join(sorted(unsupported_years))
        return GuardrailDecision(
            GuardrailAction.UNSUPPORTED,
            f"The curated data cannot answer a point-in-time question for {requested}. It "
            f"supports the {config.source_period}.",
        )

    lower = normalized.lower()
    has_state_context = any(state in lower for state in _STATE_NAMES) or bool(
        _STATE_ABBREVIATION_CONTEXT.search(normalized)
    )
    if re.search(r"\bcount(?:y|ies)\b", lower) and not has_state_context:
        return GuardrailDecision(
            GuardrailAction.CLARIFY,
            "County names are not unique. Which state should I use for that county question?",
        )

    if "washington" in lower and "washington county" not in lower:
        explicitly_state = "washington state" in lower
        explicitly_dc = bool(
            re.search(r"\b(?:washington,?\s*d\.?c\.?|district of columbia)\b", lower)
        )
        if not explicitly_state and not explicitly_dc:
            return GuardrailDecision(
                GuardrailAction.CLARIFY,
                "Do you mean Washington state or Washington, DC?",
            )

    follow_up = bool(re.match(r"^(?:what|how) about\b|^now\b|^and\b", lower))
    if follow_up and not _has_prior_context(history):
        return GuardrailDecision(
            GuardrailAction.CLARIFY,
            "I do not have an earlier result to apply that follow-up to. Please include the "
            "metric and geography in your question.",
        )

    return GuardrailDecision(
        GuardrailAction.ALLOW,
        normalized_question=normalized,
    )
