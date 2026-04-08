import json
import os
import tempfile

import streamlit as st

from src.kb_batch.api import build_api_client
from src.kb_batch.config import create_request_config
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
prompt_column = os.getenv("PROMPT_COLUMN", "A")
output_column = os.getenv("OUTPUT_COLUMN", "B")
response_time_column = os.getenv("RESPONSE_TIME_COLUMN", "C")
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
