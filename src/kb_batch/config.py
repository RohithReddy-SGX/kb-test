import argparse
import json
import os
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv

load_dotenv()


@dataclass
class ApiDefinition:
    """Template entry: stream_response=false for one JSON body; sse_message_format=text for plain-text SSE lines."""

    url: str
    headers_template: dict[str, Any]
    payload_template: dict[str, Any]
    stream_response: bool = True
    sse_message_format: str = "json"
    json_response_field: str | None = None


@dataclass
class RequestConfig:
    tenant_id: str
    timeout_seconds: int
    api_keyword: str
    api_definitions: dict[str, ApiDefinition]


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


def _env_optional(name: str, default: str | None = None) -> str | None:
    raw = os.getenv(name)
    if raw is None:
        return default
    stripped = raw.strip()
    return stripped if stripped else None


def _load_api_definitions(config_file: str) -> dict[str, ApiDefinition]:
    with open(config_file, "r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("API template file must be a JSON object")

    definitions: dict[str, ApiDefinition] = {}
    for keyword, value in data.items():
        if not isinstance(value, dict):
            raise ValueError(f"API definition for '{keyword}' must be a JSON object")
        url = value.get("url")
        headers_template = value.get("headers_template")
        payload_template = value.get("payload_template")
        if not isinstance(url, str):
            raise ValueError(f"'url' for '{keyword}' must be a string")
        if not isinstance(headers_template, dict):
            raise ValueError(f"'headers_template' for '{keyword}' must be a JSON object")
        if not isinstance(payload_template, dict):
            raise ValueError(f"'payload_template' for '{keyword}' must be a JSON object")

        stream_raw = value.get("stream_response", True)
        if not isinstance(stream_raw, bool):
            raise ValueError(f"'stream_response' for '{keyword}' must be a boolean")

        json_field = value.get("json_response_field")
        if json_field is not None and not isinstance(json_field, str):
            raise ValueError(f"'json_response_field' for '{keyword}' must be a string or omitted")

        sse_fmt = value.get("sse_message_format", "json")
        if not isinstance(sse_fmt, str):
            raise ValueError(f"'sse_message_format' for '{keyword}' must be a string")
        sse_fmt_norm = sse_fmt.strip().lower()
        if sse_fmt_norm not in ("json", "text"):
            raise ValueError(
                f"'sse_message_format' for '{keyword}' must be 'json' or 'text', got {sse_fmt!r}"
            )

        definitions[keyword.lower()] = ApiDefinition(
            url=url,
            headers_template=headers_template,
            payload_template=payload_template,
            stream_response=stream_raw,
            sse_message_format=sse_fmt_norm,
            json_response_field=json_field.strip() if isinstance(json_field, str) and json_field.strip() else None,
        )
    return definitions


def create_request_config(
    api_keyword: str,
    api_config_file: str,
    tenant_id: str,
    timeout_seconds: int,
) -> RequestConfig:
    api_definitions = _load_api_definitions(api_config_file)
    normalized_keyword = api_keyword.lower()
    if normalized_keyword not in api_definitions:
        raise ValueError(f"API_KEYWORD '{api_keyword}' not found in {api_config_file}")
    return RequestConfig(
        tenant_id=tenant_id,
        timeout_seconds=timeout_seconds,
        api_keyword=normalized_keyword,
        api_definitions=api_definitions,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Batch prompt runner: read prompts from Excel and store streamed message output."
    )
    parser.add_argument(
        "--excel",
        default=os.getenv("EXCEL_PATH"),
        help="Path to .xlsx file (or set EXCEL_PATH in .env)",
    )
    parser.add_argument(
        "--prompt-column",
        default=_env("PROMPT_COLUMN", "B"),
        help="Column letter containing prompts (Template.xlsx: B = Question)",
    )
    parser.add_argument(
        "--output-column",
        default=_env("OUTPUT_COLUMN", "D"),
        help="Column letter to write actual API responses (Template.xlsx: D = Actual Result)",
    )
    parser.add_argument(
        "--expected-column",
        default=_env("EXPECTED_COLUMN", "C"),
        help="Column letter with expected reference answers (Template.xlsx: C)",
    )
    parser.add_argument(
        "--accuracy-column",
        default=_env("ACCURACY_COLUMN", "E"),
        help="Column letter for OpenAI accuracy %% score (Template.xlsx: E)",
    )
    parser.add_argument(
        "--response-time-column",
        default=_env_optional("RESPONSE_TIME_COLUMN", None),
        help="Optional column letter for response time in seconds (omit to skip)",
    )
    parser.add_argument(
        "--openai-model",
        default=_env("OPENAI_MODEL", "gpt-4o-mini"),
        help="OpenAI model for accuracy scoring (default: gpt-4o-mini)",
    )
    parser.add_argument(
        "--overwrite-headers",
        action="store_true",
        help="Overwrite row 1 headers for actual / accuracy / time columns",
    )
    parser.add_argument(
        "--disable-accuracy",
        action="store_true",
        help="Do not read expected answers or write accuracy scores",
    )
    parser.add_argument(
        "--start-row",
        type=int,
        default=int(_env("START_ROW", "2")),
        help="Start reading from this row (default: 2)",
    )
    parser.add_argument(
        "--api-keyword",
        default=_env("API_KEYWORD", "sentriom"),
        help="API keyword to select template from .env (default: sentriom)",
    )
    parser.add_argument(
        "--api-config-file",
        default=_env("API_CONFIG_FILE", "api_templates.json"),
        help="Path to API templates JSON file (default: api_templates.json)",
    )
    parser.add_argument(
        "--expected-templates-file",
        default=(
            _env_optional("EXPECTED_RESPONSE_TEMPLATES_FILE", "expected_response_templates.json")
            or "expected_response_templates.json"
        ),
        help="Expected-response templates JSON (same keys as api_templates.json); ignored if file missing",
    )
    parser.add_argument(
        "--tenant-id",
        default=_env("TENANT_ID", "solugenix"),
        help="tenant-id header value (default: solugenix)",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=int(_env("TIMEOUT_SECONDS", "120")),
        help="HTTP timeout in seconds (default: 120)",
    )
    return parser


def _column_letter(value: str) -> str:
    return value.strip().upper()


def validate_excel_columns(
    *,
    prompt_column: str,
    output_column: str,
    expected_column: str | None,
    accuracy_column: str | None,
) -> None:
    """Ensure column letters do not collide (Template: B=Question, C=Expected, D=Actual, E=Accuracy)."""
    prompt_col = _column_letter(prompt_column)
    output_col = _column_letter(output_column)
    if prompt_col == output_col:
        raise ValueError(
            "prompt-column and output-column must differ (otherwise responses overwrite the question column). "
            "For Template.xlsx use PROMPT_COLUMN=B and OUTPUT_COLUMN=D."
        )
    if expected_column and output_col == _column_letter(expected_column):
        raise ValueError(
            "output-column cannot match expected-column (that would overwrite expected answers). "
            "For Template.xlsx use EXPECTED_COLUMN=C and OUTPUT_COLUMN=D."
        )
    if accuracy_column and output_col == _column_letter(accuracy_column):
        raise ValueError(
            "output-column cannot match accuracy-column. "
            "For Template.xlsx use OUTPUT_COLUMN=D and ACCURACY_COLUMN=E."
        )


def main() -> None:
    from .api import build_api_client
    from .expected_templates import load_expected_response_templates
    from .runner import process_excel

    args = build_parser().parse_args()
    if not args.excel:
        raise ValueError("Provide --excel or set EXCEL_PATH in .env")

    prompt_col = _column_letter(args.prompt_column)
    output_col = _column_letter(args.output_column)
    expected_column = None if args.disable_accuracy else _column_letter(args.expected_column)
    accuracy_column = None if args.disable_accuracy else _column_letter(args.accuracy_column)
    validate_excel_columns(
        prompt_column=prompt_col,
        output_column=output_col,
        expected_column=expected_column,
        accuracy_column=accuracy_column,
    )

    config = create_request_config(
        api_keyword=args.api_keyword,
        api_config_file=args.api_config_file,
        tenant_id=args.tenant_id,
        timeout_seconds=args.timeout_seconds,
    )
    api_client = build_api_client(config=config)
    rtc_raw = (args.response_time_column or "").strip()
    rtc = _column_letter(rtc_raw) if rtc_raw else None

    expected_templates_path = (args.expected_templates_file or "").strip() or None
    expected_templates = load_expected_response_templates(expected_templates_path)

    process_excel(
        excel_path=args.excel,
        prompt_column=prompt_col,
        output_column=output_col,
        response_time_column=rtc,
        start_row=args.start_row,
        api_client=api_client,
        expected_column=expected_column,
        accuracy_column=accuracy_column,
        api_keyword=config.api_keyword,
        expected_templates=expected_templates,
        openai_model=args.openai_model,
        overwrite_headers=args.overwrite_headers,
    )

