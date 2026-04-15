from collections.abc import Iterator
from dataclasses import dataclass

import openpyxl


@dataclass
class PromptRow:
    row_index: int
    prompt: str


class ExcelPromptStore:
    """Utility class that encapsulates all Excel read/write logic."""

    def __init__(self, excel_path: str):
        self.excel_path = excel_path
        self.workbook = openpyxl.load_workbook(excel_path)
        self.sheet = self.workbook.active

    def iter_prompts(self, prompt_column: str, start_row: int) -> Iterator[PromptRow]:
        for row in range(start_row, self.sheet.max_row + 1):
            prompt_value = self.sheet[f"{prompt_column}{row}"].value
            if prompt_value is None or str(prompt_value).strip() == "":
                continue
            yield PromptRow(row_index=row, prompt=str(prompt_value).strip())

    def read_cell_text(self, column: str, row_index: int) -> str | None:
        value = self.sheet[f"{column}{row_index}"].value
        if value is None:
            return None
        text = str(value).strip()
        return text if text else None

    def write_response(self, output_column: str, row_index: int, response_text: str) -> None:
        self.sheet[f"{output_column}{row_index}"] = response_text

    def write_response_time(self, time_column: str, row_index: int, seconds: float) -> None:
        self.sheet[f"{time_column}{row_index}"] = round(seconds, 3)

    def write_accuracy(self, accuracy_column: str, row_index: int, value: str | float | None) -> None:
        cell = self.sheet[f"{accuracy_column}{row_index}"]
        if value is None or value == "":
            cell.value = None
        elif isinstance(value, float):
            cell.value = round(value, 2)
        else:
            cell.value = value

    def write_result_headers(
        self,
        *,
        actual_column: str,
        time_column: str | None = None,
        accuracy_column: str | None = None,
        overwrite: bool = False,
    ) -> None:
        if not overwrite:
            return
        self.sheet[f"{actual_column}1"] = "Actual Result"
        if accuracy_column:
            self.sheet[f"{accuracy_column}1"] = "Accuracy %"
        if time_column:
            self.sheet[f"{time_column}1"] = "Time (s)"

    def save(self) -> None:
        self.workbook.save(self.excel_path)

