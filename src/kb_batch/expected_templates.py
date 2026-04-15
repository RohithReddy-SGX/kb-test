import json
import os
from typing import Any


def render_expected_template(template: str, prompt: str) -> str:
    """Replace placeholders in expected text. Supported: {{prompt}}."""
    return template.replace("{{prompt}}", prompt).strip()


def _coerce_entry(keyword: str, value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        text = value.get("text") or value.get("expected") or value.get("template")
        if text is None:
            return ""
        if not isinstance(text, str):
            raise ValueError(f"expected response template for '{keyword}' must be a string in text/expected/template")
        return text.strip()
    raise ValueError(f"expected response template for '{keyword}' must be a string or an object with text/expected/template")


def load_expected_response_templates(path: str | None) -> dict[str, str]:
    """Load expected-response templates keyed like api_templates.json (normalized lowercase keys)."""
    if not path or not str(path).strip():
        return {}
    resolved = str(path).strip()
    if not os.path.isfile(resolved):
        return {}

    with open(resolved, encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("Expected response templates file must be a JSON object")

    out: dict[str, str] = {}
    for keyword, value in data.items():
        out[keyword.lower()] = _coerce_entry(keyword, value)
    return out


def resolve_expected_text_for_row(
    *,
    cell_text: str | None,
    api_keyword: str,
    prompt_text: str,
    templates_by_keyword: dict[str, str],
) -> str | None:
    """Prefer Excel cell; otherwise use template for the current API keyword if non-empty."""
    if cell_text:
        return cell_text
    tmpl = templates_by_keyword.get(api_keyword.lower())
    if not tmpl:
        return None
    return render_expected_template(tmpl, prompt_text)
