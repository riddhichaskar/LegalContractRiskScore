import re
import streamlit as st
from utils.helpers import escape_html


def _highlight_term(text: str, term: str) -> str:
    safe_text = escape_html(text)
    safe_term = escape_html(term.strip())
    if not safe_term:
        return safe_text
    pattern = re.escape(safe_term)
    return re.sub(
        f"({pattern})",
        r"<mark class='keyword-highlight'>\1</mark>",
        safe_text,
        flags=re.IGNORECASE,
    )


def render_document_viewer():
    st.title("Document Viewer")
    st.caption("Full contract text reader with active clause cross-referencing.")

    if not st.session_state.contract_text.strip():
        st.info("No active document loaded. Upload or paste a contract on the Dashboard.")
        return

    st.markdown(f"**Document Name:** `{st.session_state.uploaded_filename or 'Pasted Text Document'}`")

    doc_search = st.text_input("Search Document Text", placeholder="Type keywords to locate in text...")

    raw_content = st.session_state.contract_text
    active_clause = st.session_state.get("active_clause_text", "").strip()

    if doc_search.strip():
        content = _highlight_term(raw_content, doc_search)
    elif active_clause:
        content = _highlight_term(raw_content, active_clause)
    else:
        content = escape_html(raw_content)

    st.markdown("##### Full Document Text")
    st.markdown(
        f"<div class='document-preview-box'>{content}</div>",
        unsafe_allow_html=True
    )
