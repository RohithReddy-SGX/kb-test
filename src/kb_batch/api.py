import json
from abc import ABC, abstractmethod
from uuid import uuid4
from typing import Any

import requests

from .config import ApiDefinition, RequestConfig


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

        with requests.post(
            self.api_definition.url,
            headers=headers,
            json=payload,
            stream=True,
            timeout=self.config.timeout_seconds,
        ) as response:
            response.raise_for_status()
            return parse_sse_stream(response)


def build_api_client(config: RequestConfig) -> ChatApiClient:
    return SentriomApiClient(
        config=config,
        api_definition=config.api_definitions[config.api_keyword],
    )

