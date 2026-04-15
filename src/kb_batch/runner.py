import os
import requests
from collections.abc import Callable
from time import perf_counter

from .api import ChatApiClient
from .expected_templates import resolve_expected_text_for_row
from .utils.accuracy import score_accuracy_percent
from .utils.excel import ExcelPromptStore


def _write_accuracy_cell(
    store: ExcelPromptStore,
    *,
    row_index: int,
    expected_column: str | None,
    accuracy_column: str | None,
    llm_enabled: bool,
    openai_model: str,
    actual_text: str,
    expected_text: str | None,
) -> None:
    if not expected_column or not accuracy_column:
        return
    if not expected_text:
        store.write_accuracy(accuracy_column, row_index, "N/A")
        return
    if actual_text.startswith("ERROR:"):
        store.write_accuracy(accuracy_column, row_index, "N/A")
        return
    if not llm_enabled:
        store.write_accuracy(accuracy_column, row_index, "N/A")
        return
    try:
        pct = score_accuracy_percent(expected_text, actual_text, model=openai_model)
        store.write_accuracy(accuracy_column, row_index, pct)
    except Exception as exc:  # noqa: BLE001
        store.write_accuracy(accuracy_column, row_index, f"ERR: {exc}")


def process_excel(
    excel_path: str,
    prompt_column: str,
    output_column: str,
    response_time_column: str | None,
    start_row: int,
    api_client: ChatApiClient,
    *,
    expected_column: str | None = None,
    accuracy_column: str | None = None,
    api_keyword: str = "",
    expected_templates: dict[str, str] | None = None,
    openai_model: str = "gpt-4o-mini",
    overwrite_headers: bool = False,
    on_progress: Callable[[dict], None] | None = None,
) -> None:
    store = ExcelPromptStore(excel_path)
    store.write_result_headers(
        actual_column=output_column,
        time_column=response_time_column,
        accuracy_column=accuracy_column,
        overwrite=overwrite_headers,
    )
    prompt_rows = list(store.iter_prompts(prompt_column=prompt_column, start_row=start_row))
    total = len(prompt_rows)

    accuracy_cols_configured = bool(expected_column and accuracy_column)
    llm_enabled = accuracy_cols_configured and bool(os.getenv("OPENAI_API_KEY", "").strip())
    if accuracy_cols_configured and not llm_enabled:
        print(
            "Warning: OPENAI_API_KEY is not set; accuracy column will show N/A where expected text exists."
        )
    templates = expected_templates or {}

    if on_progress is not None:
        on_progress({"event": "start", "total": total})

    for completed, prompt_row in enumerate(prompt_rows, start=0):
        print(f"Row {prompt_row.row_index}: sending prompt...")
        if on_progress is not None:
            on_progress(
                {
                    "event": "row_started",
                    "row_index": prompt_row.row_index,
                    "completed": completed,
                    "total": total,
                }
            )

        try:
            start_time = perf_counter()
            answer = api_client.get_response(prompt=prompt_row.prompt)
            elapsed_seconds = perf_counter() - start_time
            store.write_response(
                output_column=output_column,
                row_index=prompt_row.row_index,
                response_text=answer,
            )
            if response_time_column:
                store.write_response_time(
                    time_column=response_time_column,
                    row_index=prompt_row.row_index,
                    seconds=elapsed_seconds,
                )
            cell_expected = (
                store.read_cell_text(expected_column, prompt_row.row_index)
                if expected_column
                else None
            )
            resolved_expected = resolve_expected_text_for_row(
                cell_text=cell_expected,
                api_keyword=api_keyword,
                prompt_text=prompt_row.prompt,
                templates_by_keyword=templates,
            )
            _write_accuracy_cell(
                store,
                row_index=prompt_row.row_index,
                expected_column=expected_column,
                accuracy_column=accuracy_column,
                llm_enabled=llm_enabled,
                openai_model=openai_model,
                actual_text=answer,
                expected_text=resolved_expected,
            )
            print(f"Row {prompt_row.row_index}: response saved.")
            if on_progress is not None:
                on_progress(
                    {
                        "event": "row_completed",
                        "row_index": prompt_row.row_index,
                        "completed": completed + 1,
                        "total": total,
                        "elapsed_seconds": round(elapsed_seconds, 3),
                    }
                )
        except requests.RequestException as exc:
            err_text = f"ERROR: {exc}"
            store.write_response(
                output_column=output_column,
                row_index=prompt_row.row_index,
                response_text=err_text,
            )
            cell_expected = (
                store.read_cell_text(expected_column, prompt_row.row_index)
                if expected_column
                else None
            )
            resolved_expected = resolve_expected_text_for_row(
                cell_text=cell_expected,
                api_keyword=api_keyword,
                prompt_text=prompt_row.prompt,
                templates_by_keyword=templates,
            )
            _write_accuracy_cell(
                store,
                row_index=prompt_row.row_index,
                expected_column=expected_column,
                accuracy_column=accuracy_column,
                llm_enabled=llm_enabled,
                openai_model=openai_model,
                actual_text=err_text,
                expected_text=resolved_expected,
            )
            print(f"Row {prompt_row.row_index}: request failed ({exc}).")
            if on_progress is not None:
                on_progress(
                    {
                        "event": "row_completed",
                        "row_index": prompt_row.row_index,
                        "completed": completed + 1,
                        "total": total,
                        "error": str(exc),
                    }
                )

    store.save()
    print(f"Completed. Updated file: {excel_path}")
    if on_progress is not None:
        on_progress({"event": "done", "total": total})
