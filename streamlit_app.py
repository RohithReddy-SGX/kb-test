import json
import os
import tempfile

import streamlit as st

from src.kb_batch.api import build_api_client
from src.kb_batch.config import create_request_config, validate_excel_columns
from src.kb_batch.expected_templates import load_expected_response_templates
from src.kb_batch.runner import process_excel


st.set_page_config(page_title="KB Batch Runner", page_icon=":speech_balloon:")
st.title("KB Batch Runner")
st.write("Upload an Excel file, run prompts, and download the updated file.")

api_config_file = os.getenv("API_CONFIG_FILE", "api_templates.json")
with open(api_config_file, "r", encoding="utf-8") as api_file:
    api_templates = json.load(api_file)
api_keywords = list(api_templates.keys())
default_keyword = os.getenv("API_KEYWORD", "sentriom")
default_index = api_keywords.index(default_keyword) if default_keyword in api_keywords else 0
api_keyword = st.selectbox("API keyword", options=api_keywords, index=default_index)
tenant_id = st.text_input("Tenant ID", value=os.getenv("TENANT_ID", "solugenix"))

timeout_seconds = int(os.getenv("TIMEOUT_SECONDS", "120"))
prompt_column = os.getenv("PROMPT_COLUMN", "B")
output_column = os.getenv("OUTPUT_COLUMN", "D")
expected_column = os.getenv("EXPECTED_COLUMN", "C")
accuracy_column = os.getenv("ACCURACY_COLUMN", "E")
response_time_column = (os.getenv("RESPONSE_TIME_COLUMN") or "F").strip() or None
openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
disable_accuracy = os.getenv("DISABLE_ACCURACY", "").strip().lower() in {"1", "true", "yes"}
expected_templates_file = os.getenv("EXPECTED_RESPONSE_TEMPLATES_FILE", "expected_response_templates.json")
start_row = int(os.getenv("START_ROW", "2"))

uploaded_file = st.file_uploader("Upload Excel file (.xlsx)", type=["xlsx"])
# st.caption("Each run uses a separate temporary file, so concurrent users do not overwrite each other.")

if uploaded_file is not None and st.button("Run batch", type="primary"):
    temp_path = ""
    try:
        request_config = create_request_config(
            api_keyword=api_keyword,
            api_config_file=api_config_file,
            tenant_id=tenant_id,
            timeout_seconds=int(timeout_seconds),
        )
        api_client = build_api_client(config=request_config)
        expected_templates = load_expected_response_templates(expected_templates_file)

        validate_excel_columns(
            prompt_column=prompt_column,
            output_column=output_column,
            expected_column=None if disable_accuracy else expected_column,
            accuracy_column=None if disable_accuracy else accuracy_column,
        )

        with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as temp_file:
            temp_file.write(uploaded_file.getvalue())
            temp_path = temp_file.name

        progress_bar = st.progress(0)

        def on_progress(event: dict) -> None:
            total = int(event.get("total", 0))
            completed = int(event.get("completed", 0))
            if total <= 0:
                progress_bar.progress(100)
                return
            percentage = int((completed / total) * 100)
            progress_bar.progress(min(max(percentage, 0), 100))

        with st.spinner("Processing prompts..."):
            process_excel(
                excel_path=temp_path,
                prompt_column=prompt_column,
                output_column=output_column,
                response_time_column=response_time_column,
                start_row=int(start_row),
                api_client=api_client,
                expected_column=None if disable_accuracy else expected_column,
                accuracy_column=None if disable_accuracy else accuracy_column,
                api_keyword=request_config.api_keyword,
                expected_templates=expected_templates,
                openai_model=openai_model,
                on_progress=on_progress,
            )

        with open(temp_path, "rb") as result_file:
            output_bytes = result_file.read()

        st.success("Completed successfully.")
        st.download_button(
            label="Download updated Excel",
            data=output_bytes,
            file_name=f"updated_{uploaded_file.name}",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    except Exception as exc:  # noqa: BLE001
        st.error(f"Run failed: {exc}")
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
