import requests
from collections.abc import Callable
from time import perf_counter

from .api import ChatApiClient
from .utils.excel import ExcelPromptStore


def process_excel(
    excel_path: str,
    prompt_column: str,
    output_column: str,
    response_time_column: str,
    start_row: int,
    api_client: ChatApiClient,
    on_progress: Callable[[dict], None] | None = None,
) -> None:
    store = ExcelPromptStore(excel_path)
    prompt_rows = list(store.iter_prompts(prompt_column=prompt_column, start_row=start_row))
    total = len(prompt_rows)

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
            store.write_response_time(
                time_column=response_time_column,
                row_index=prompt_row.row_index,
                seconds=elapsed_seconds,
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
            store.write_response(
                output_column=output_column,
                row_index=prompt_row.row_index,
                response_text=f"ERROR: {exc}",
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

