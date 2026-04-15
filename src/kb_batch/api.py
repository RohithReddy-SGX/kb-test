import json
from abc import ABC, abstractmethod
from uuid import uuid4
from typing import Any

import requests

from .config import ApiDefinition, RequestConfig

_JSON_FALLBACK_KEYS = ("answer", "response", "message", "content", "text", "result", "output")


def _get_by_dot_path(obj: Any, path: str) -> Any:
    cur: Any = obj
    for part in path.split("."):
        if not part:
            continue
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _extract_text_from_json(data: Any, field: str | None) -> str | None:
    if field:
        got = _get_by_dot_path(data, field)
        if got is not None:
            if isinstance(got, str):
                return got.strip()
            if isinstance(got, (int, float, bool)):
                return str(got)
            if isinstance(got, dict):
                inner = _extract_text_from_json(got, None)
                if inner:
                    return inner
            if not isinstance(got, (dict, list)):
                return str(got).strip()
    if isinstance(data, dict):
        for key in _JSON_FALLBACK_KEYS:
            if key not in data or data[key] is None:
                continue
            val = data[key]
            if isinstance(val, str):
                return val.strip()
            if isinstance(val, (int, float, bool)):
                return str(val)
        nested = data.get("data")
        if isinstance(nested, str) and nested.strip():
            return nested.strip()
        if isinstance(nested, dict):
            inner = _extract_text_from_json(nested, None)
            if inner:
                return inner
    return None


def parse_json_body(response: requests.Response, definition: ApiDefinition) -> str:
    """Parse a single JSON response and return assistant text."""
    try:
        data = response.json()
    except json.JSONDecodeError as exc:
        raise ValueError(f"API returned non-JSON body (status {response.status_code})") from exc

    text = _extract_text_from_json(data, definition.json_response_field)
    if text:
        return text

    keys = list(data.keys()) if isinstance(data, dict) else type(data).__name__
    hint = (
        f" Set 'json_response_field' in api_templates.json for this API (keys in response: {keys})."
    )
    if definition.json_response_field:
        raise ValueError(
            f"JSON path '{definition.json_response_field}' did not yield text.{hint}"
        )
    raise ValueError(f"Could not find answer text in JSON response.{hint}")


def parse_sse_stream(response: requests.Response) -> str:
    """Parse SSE stream and return concatenated `type=message` text."""
    message_parts: list[str] = []

    for raw_line in response.iter_lines(decode_unicode=True):
        if not raw_line or not raw_line.startswith("data: "):
            continue

        payload = raw_line[6:].strip()
        if payload == "[DONE]":
            break

        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            continue

        if data.get("type") == "message":
            message_parts.append(data.get("content", ""))
        elif data.get("type") == "done" and data.get("done") is True:
            break

    return "".join(message_parts).strip()


def parse_sse_plain_text_stream(response: requests.Response) -> str:
    """Parse SSE where each `data:` line is plain text (e.g. Nova Helpdesk), not JSON."""
    parts: list[str] = []
    for raw_line in response.iter_lines(decode_unicode=True):
        if not raw_line or not raw_line.startswith("data:"):
            continue
        payload = raw_line[5:].lstrip()
        if payload == "[DONE]":
            break
        if not payload:
            continue
        if "__PROMPT_ID__" in payload:
            continue
        parts.append(payload)
    return "\n".join(parts).strip()


class ChatApiClient(ABC):
    """Interface for chat API providers."""

    @abstractmethod
    def get_response(self, prompt: str) -> str:
        """Return final assistant text for a prompt."""


class SentriomApiClient(ChatApiClient):
    """Generic template-based API client."""

    def __init__(self, config: RequestConfig, api_definition: ApiDefinition):
        self.config = config
        self.api_definition = api_definition

    def _render_value(self, value: Any, context: dict[str, str]) -> Any:
        if isinstance(value, dict):
            return {k: self._render_value(v, context) for k, v in value.items()}
        if isinstance(value, list):
            return [self._render_value(item, context) for item in value]
        if isinstance(value, str):
            rendered = value
            for key, replacement in context.items():
                rendered = rendered.replace(f"{{{{{key}}}}}", replacement)
            return rendered
        return value

    def get_response(self, prompt: str) -> str:
        context = {
            "prompt": prompt,
            "conversation_id": str(uuid4()),
            "tenant_id": self.config.tenant_id,
        }
        headers = self._render_value(self.api_definition.headers_template, context)
        payload = self._render_value(self.api_definition.payload_template, context)

        if self.api_definition.stream_response:
            with requests.post(
                self.api_definition.url,
                headers=headers,
                json=payload,
                stream=True,
                timeout=self.config.timeout_seconds,
            ) as response:
                response.raise_for_status()
                if self.api_definition.sse_message_format == "text":
                    return parse_sse_plain_text_stream(response)
                return parse_sse_stream(response)

        response = requests.post(
            self.api_definition.url,
            headers=headers,
            json=payload,
            stream=False,
            timeout=self.config.timeout_seconds,
        )
        try:
            response.raise_for_status()
            return parse_json_body(response, self.api_definition)
        finally:
            response.close()


def build_api_client(config: RequestConfig) -> ChatApiClient:
    return SentriomApiClient(
        config=config,
        api_definition=config.api_definitions[config.api_keyword],
    )

