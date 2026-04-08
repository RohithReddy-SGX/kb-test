import argparse
import json
import os
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv

load_dotenv()


@dataclass
class ApiDefinition:
    url: str
    headers_template: dict[str, Any]
    payload_template: dict[str, Any]


@dataclass
class RequestConfig:
    tenant_id: str
    timeout_seconds: int
    api_keyword: str
    api_definitions: dict[str, ApiDefinition]


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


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
        definitions[keyword.lower()] = ApiDefinition(
            url=url,
            headers_template=headers_template,
            payload_template=payload_template,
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
        default=_env("PROMPT_COLUMN", "A"),
        help="Column letter containing prompts (default: A)",
    )
    parser.add_argument(
        "--output-column",
        default=_env("OUTPUT_COLUMN", "B"),
        help="Column letter to write final responses (default: B)",
    )
    parser.add_argument(
        "--response-time-column",
        default=_env("RESPONSE_TIME_COLUMN", "C"),
        help="Column letter to write response time in seconds (default: C)",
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


def main() -> None:
    from .api import build_api_client
    from .runner import process_excel

    args = build_parser().parse_args()
    if not args.excel:
        raise ValueError("Provide --excel or set EXCEL_PATH in .env")

    config = create_request_config(
        api_keyword=args.api_keyword,
        api_config_file=args.api_config_file,
        tenant_id=args.tenant_id,
        timeout_seconds=args.timeout_seconds,
    )
    api_client = build_api_client(config=config)
    process_excel(
        excel_path=args.excel,
        prompt_column=args.prompt_column,
        output_column=args.output_column,
        response_time_column=args.response_time_column,
        start_row=args.start_row,
        api_client=api_client,
    )

