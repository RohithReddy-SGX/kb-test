# Batch Streamed Responses To Excel

## Project structure

- `stream_batch_excel.py` - lightweight entrypoint
- `src/kb_batch/config.py` - request config + CLI argument parsing
- `src/kb_batch/runner.py` - batch orchestration
- `src/kb_batch/api.py` - template-based API client + stream parsing
- `src/kb_batch/utils/excel.py` - Excel read/write utility (all workbook logic)

Use `stream_batch_excel.py` to:
- read prompts from an Excel column
- send each prompt to the streaming chat API
- collect only `data: {"type":"message","content":"..."}` chunks
- write the final combined response back into Excel

## Input Excel format
- Put prompts in one column (default: `A`)
- Keep header in row `1` and data from row `2` onward
- Responses are written to output column (default: `B`)

## Setup (uv)

```bash
uv sync
```

## Run (uv)

```bash
uv run python stream_batch_excel.py ^
  --excel "Prompts.xlsx" ^
  --api-keyword "sentriom" ^
  --prompt-column A ^
  --output-column B ^
  --response-time-column C ^
  --start-row 2
```

Run with `.env` defaults only:

```bash
uv run python stream_batch_excel.py
```

## Streamlit UI

Run:

```bash
uv run streamlit run streamlit_app.py
```

UI flow:
- Upload `.xlsx` file
- Set API/environment options (pre-filled from `.env`)
- Click `Run batch`
- Download the updated Excel file

## Use .env

- Copy `.env.example` to `.env`
- Update values as needed
- CLI args still override `.env` values when provided

Example `.env` keys:
- `EXCEL_PATH`
- `API_KEYWORD` (switch API with one keyword)
- `API_CONFIG_FILE` (JSON file containing API templates)
- `TENANT_ID` (default `solugenix`)
- `TIMEOUT_SECONDS`
- `PROMPT_COLUMN`, `OUTPUT_COLUMN`, `START_ROW`
- `RESPONSE_TIME_COLUMN` (where response time in seconds is stored)
- API templates now live in `api_templates.json`

## Optional arguments
- `--api-keyword` (default from `.env`: `API_KEYWORD`)
- `--api-config-file` (default from `.env`: `API_CONFIG_FILE`)
- `--tenant-id` (default: `solugenix`)
- `--timeout-seconds` (default: `120`)

`conversation-id` is auto-generated for every request row.
`response time` per row is saved in `RESPONSE_TIME_COLUMN` (default `C`).

## API template JSON format

Use `api_templates.json`:

```json
{
  "sentriom": {
    "url": "https://apps.solugenix.com/api/sentriom/ai/conversations/chat",
    "headers_template": {
      "Content-Type": "application/json",
      "conversation-id": "{{conversation_id}}",
      "tenant-id": "{{tenant_id}}",
      "kb": "true",
      "stream": "true"
    },
    "payload_template": {
      "model_key": "gpt-4o",
      "model_source": "openai",
      "prompt": "{{prompt}}",
      "file_ids": []
    }
  }
}
```
