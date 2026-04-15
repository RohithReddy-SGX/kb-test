import json
import os
from typing import Any

from openai import OpenAI

_MAX_CHARS = 14_000

_SYSTEM = (
    "You compare an expected reference answer with an actual model response. "
    "Score semantic and factual alignment from 0 to 100, where 100 means the actual answer "
    "conveys the same essential meaning and key facts as the expected answer (wording may differ). "
    "Respond with a JSON object only, shape: {\"accuracy_percent\": <number>}."
)


def _truncate(text: str) -> str:
    text = text.strip()
    if len(text) <= _MAX_CHARS:
        return text
    return text[:_MAX_CHARS] + "\n...[truncated]"


def _parse_accuracy_json(raw: str) -> float:
    data: dict[str, Any] = json.loads(raw)
    value = data.get("accuracy_percent")
    if value is None:
        raise ValueError("missing accuracy_percent in model JSON")
    pct = float(value)
    if pct != pct:  # NaN
        raise ValueError("accuracy_percent is not a valid number")
    return max(0.0, min(100.0, pct))


def score_accuracy_percent(expected: str, actual: str, *, model: str) -> float:
    """Return alignment score 0–100 via OpenAI chat completions."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key or not str(api_key).strip():
        raise ValueError("OPENAI_API_KEY is not set")

    client = OpenAI(api_key=api_key)
    payload = {
        "expected": _truncate(expected),
        "actual": _truncate(actual),
    }
    completion = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
    )
    raw = completion.choices[0].message.content
    if not raw or not raw.strip():
        raise ValueError("empty response from OpenAI")
    return _parse_accuracy_json(raw.strip())
