"""Cortex Analyst transport, payload construction, and response parsing."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from typing import Any, Protocol

from census_agent.config import AgentConfig
from census_agent.errors import AnalystResponseError, AnalystUnavailableError
from census_agent.models import AnalystResponse


class AnalystTransport(Protocol):
    def send(self, payload: Mapping[str, Any], timeout_ms: int) -> Mapping[str, Any]: ...


def _content_size(message: Mapping[str, Any]) -> int:
    try:
        return len(json.dumps(message, default=str))
    except TypeError:
        return len(str(message))


def trim_history(
    history: Sequence[Mapping[str, Any]],
    max_messages: int,
    max_chars: int,
) -> list[Mapping[str, Any]]:
    """Retain the newest bounded history while preserving chronological order."""

    retained: list[Mapping[str, Any]] = []
    size = 0
    for message in reversed(history[-max_messages:]):
        message_size = _content_size(message)
        if retained and size + message_size > max_chars:
            break
        if not retained and message_size > max_chars:
            continue
        retained.append(message)
        size += message_size
    retained.reverse()
    return retained


def parse_analyst_response(payload: Mapping[str, Any]) -> AnalystResponse:
    """Parse documented Analyst content blocks and ignore unknown future types."""

    message = payload.get("message")
    if not isinstance(message, Mapping):
        raise AnalystResponseError("Analyst response did not contain a message")
    content = message.get("content", ())
    if not isinstance(content, Sequence) or isinstance(content, (str, bytes)):
        raise AnalystResponseError("Analyst message content had an unexpected shape")

    texts: list[str] = []
    suggestions: list[str] = []
    sql_statements: list[str] = []
    for block in content:
        if not isinstance(block, Mapping):
            continue
        block_type = str(block.get("type", "")).lower()
        if block_type == "text" and isinstance(block.get("text"), str):
            texts.append(str(block["text"]))
        elif block_type in {"suggestion", "suggestions"}:
            values = block.get("suggestions", ())
            if isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
                suggestions.extend(str(value) for value in values if str(value).strip())
        elif block_type == "sql" and isinstance(block.get("statement"), str):
            sql_statements.append(str(block["statement"]))

    if len(sql_statements) > 1:
        raise AnalystResponseError("Analyst returned multiple SQL statements")

    warnings: list[str] = []
    for warning in payload.get("warnings", ()) or ():
        if isinstance(warning, Mapping) and warning.get("message"):
            warnings.append(str(warning["message"]))
        elif isinstance(warning, str):
            warnings.append(warning)

    metadata = payload.get("response_metadata")
    safe_metadata = metadata if isinstance(metadata, Mapping) else {}
    request_id = payload.get("request_id") or safe_metadata.get("request_id")
    return AnalystResponse(
        text=tuple(texts),
        suggestions=tuple(dict.fromkeys(suggestions)),
        sql=sql_statements[0] if sql_statements else None,
        warnings=tuple(warnings),
        request_id=str(request_id) if request_id else None,
        response_metadata=safe_metadata,
    )


@dataclass(slots=True)
class CortexAnalystClient:
    transport: AnalystTransport
    config: AgentConfig

    def ask(
        self,
        question: str,
        history: Sequence[Mapping[str, Any]],
    ) -> AnalystResponse:
        bounded_history = trim_history(
            history,
            max_messages=self.config.max_history_messages,
            max_chars=self.config.max_history_chars,
        )
        messages = [
            *bounded_history,
            {"role": "user", "content": [{"type": "text", "text": question}]},
        ]
        payload = {
            "messages": messages,
            "semantic_view": self.config.semantic_view,
            "stream": False,
        }
        raw_response = self.transport.send(payload, self.config.analyst_timeout_ms)
        status = raw_response.get("status", 200)
        if not isinstance(status, int) or status >= 400:
            raise AnalystUnavailableError("Cortex Analyst request failed")

        content: Any = raw_response.get("content", raw_response)
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except json.JSONDecodeError as exc:
                raise AnalystResponseError("Analyst returned invalid JSON") from exc
        if not isinstance(content, Mapping):
            raise AnalystResponseError("Analyst returned an unexpected payload")
        return parse_analyst_response(content)


class SnowflakeInternalAnalystTransport:
    """Warehouse-runtime transport using Streamlit in Snowflake's internal API."""

    endpoint = "/api/v2/cortex/analyst/message"

    def send(self, payload: Mapping[str, Any], timeout_ms: int) -> Mapping[str, Any]:
        try:
            import _snowflake
        except ImportError as exc:  # pragma: no cover - available only in Snowflake
            raise AnalystUnavailableError(
                "The Snowflake internal API is unavailable outside Streamlit in Snowflake"
            ) from exc

        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cortex-analyst")
        future = executor.submit(
            _snowflake.send_snow_api_request,
            "POST",
            self.endpoint,
            {},
            {},
            dict(payload),
            None,
            timeout_ms,
        )
        try:
            response = future.result(timeout=timeout_ms / 1000)
        except FutureTimeoutError as exc:  # pragma: no cover - live Snowflake boundary
            future.cancel()
            executor.shutdown(wait=False, cancel_futures=True)
            raise AnalystUnavailableError("Cortex Analyst request timed out") from exc
        except Exception as exc:  # pragma: no cover - live Snowflake boundary
            executor.shutdown(wait=False, cancel_futures=True)
            raise AnalystUnavailableError("Cortex Analyst request failed") from exc
        else:
            executor.shutdown(wait=False)

        if not isinstance(response, Mapping):
            raise AnalystResponseError("Snowflake returned an unexpected Analyst response")
        return response
