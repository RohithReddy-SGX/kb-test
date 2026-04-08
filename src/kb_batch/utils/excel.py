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

    def write_response(self, output_column: str, row_index: int, response_text: str) -> None:
        self.sheet[f"{output_column}{row_index}"] = response_text

    def write_response_time(self, time_column: str, row_index: int, seconds: float) -> None:
        self.sheet[f"{time_column}{row_index}"] = round(seconds, 3)

    def save(self) -> None:
        self.workbook.save(self.excel_path)

