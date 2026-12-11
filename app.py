"""Streamlit Document Hub for managing scattered multi-version files."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from docvault_version_hub.config import DEFAULT_DEMO_DIR, Settings
from docvault_version_hub.diffing import diff_documents
from docvault_version_hub.registry import DocumentRegistry
from docvault_version_hub.sample_docs import build_demo_workspace

st.set_page_config(page_title="DocVault Version Hub", layout="wide")
st.title("DocVault Version Hub")
st.caption("Scattered Document Scanner, SHA-256 Deduplicator, Version Lineage, Diff Engine & Full-Text Search")

settings = Settings.from_env()
registry = DocumentRegistry(settings.db_path)

with st.sidebar:
    st.header("Workspace Scanner")
    folder_input = st.text_input("Folder Path to Index", value=str(DEFAULT_DEMO_DIR))
    col_b1, col_b2 = st.columns(2)
    if col_b1.button("Scan Folder", type="primary", width="stretch"):
        target = Path(folder_input)
        if target.is_dir():
            summary = registry.index_workspace(target, max_file_bytes=settings.max_file_bytes)
            st.success(f"Indexed {summary.scanned_files} files ({summary.exact_duplicates_count} duplicates).")
        else:
            st.error(f"Directory not found: {target}")

    if col_b2.button("Load Demo Docs", width="stretch"):
        demo_dir = build_demo_workspace(DEFAULT_DEMO_DIR)
        summary = registry.index_workspace(demo_dir)
        st.success(f"Seeded & indexed {summary.scanned_files} sample files.")

if registry.summary_stats()["total_files"] == 0:
    demo_dir = build_demo_workspace(DEFAULT_DEMO_DIR)
    registry.index_workspace(demo_dir)

stats = registry.summary_stats()
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total Files", stats["total_files"])
k2.metric("Doc Families", stats["doc_families"])
k3.metric("Active Latest", stats["active_latest"])
k4.metric("Superseded", stats["superseded"])
k5.metric("Exact Duplicates", stats["duplicates"])

tab_lineage, tab_diff, tab_search = st.tabs(
    ["1. Version Lineage & Cleanup", "2. Version Diff Viewer", "3. Full-Text Search"]
)

with tab_lineage:
    families = registry.list_families()
    fam_df = pd.DataFrame(families)
    if not fam_df.empty:
        st.plotly_chart(
            px.bar(
                fam_df,
                x="doc_family",
                y=["active_count", "superseded_count", "duplicate_count"],
                title="Document Versions & Duplicates by Family",
                barmode="stack",
            ),
            width="stretch",
        )

    status_filter = st.selectbox("Filter by Status", ["ALL", "ACTIVE_LATEST", "SUPERSEDED", "DUPLICATE"])
    docs = registry.list_documents(status=None if status_filter == "ALL" else status_filter)
    st.dataframe(pd.DataFrame(docs), width="stretch")

with tab_diff:
    all_docs = registry.list_documents()
    if len(all_docs) >= 2:
        fam_names = sorted({d["doc_family"] for d in all_docs})
        selected_fam = st.selectbox("Select Document Family", fam_names)
        fam_docs = [d for d in all_docs if d["doc_family"] == selected_fam and d["status"] != "DUPLICATE"]
        if len(fam_docs) < 2:
            st.info("This family has fewer than 2 distinct versions to diff.")
        else:
            labels = {f"{d['file_name']} ({d['version_tag']} | {d['status']})": d["doc_id"] for d in fam_docs}
            keys = list(labels.keys())
            c1, c2 = st.columns(2)
            old_label = c1.selectbox("Older Version", keys, index=len(keys) - 1)
            new_label = c2.selectbox("Newer Version", keys, index=0)

            old_doc = registry.get_document(labels[old_label])
            new_doc = registry.get_document(labels[new_label])
            if old_doc and new_doc:
                d_res = diff_documents(old_doc, new_doc)
                m1, m2, m3 = st.columns(3)
                m1.metric("Similarity", f"{d_res.similarity_ratio * 100:.1f}%")
                m2.metric("Added Lines", d_res.added_lines)
                m3.metric("Removed Lines", d_res.removed_lines)

                if d_res.json_schema_diff is not None:
                    st.subheader("JSON Form Schema Key Diff")
                    st.json(d_res.json_schema_diff)

                st.subheader("Unified Diff")
                st.code(d_res.unified_diff or "No differences.", language="diff")

with tab_search:
    q = st.text_input("Search across PDF, DOCX, Markdown, and JSON", placeholder="e.g. MOD-11, autofill, birth_date")
    only_latest = st.checkbox("Search only ACTIVE_LATEST versions", value=True)
    if q:
        hits = registry.search(q, only_latest=only_latest)
        if hits:
            st.dataframe(pd.DataFrame(hits), width="stretch")
        else:
            st.info("No matching documents found.")
