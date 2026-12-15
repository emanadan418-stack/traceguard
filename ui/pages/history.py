"""Experiment History page – browse past runs, inspect, export."""
from __future__ import annotations
import json

import streamlit as st
import pandas as pd

from traceguard.database import db
from traceguard.tracing.manager import TraceManager
from ui.styles import status_badge


def render():
    st.markdown("## Experiment History")
    st.markdown("---")

    runs = db.list_runs(limit=200)
    if not runs:
        st.info("No runs in history yet.")
        return

    # ── Stats bar ──────────────────────────────────────────────────────
    total = len(runs)
    completed = sum(1 for r in runs if r["status"] == "completed")
    failed = sum(1 for r in runs if r["status"] == "failed")
    c1, c2, c3 = st.columns(3)
    c1.metric("Total Runs", total)
    c2.metric("Completed", completed)
    c3.metric("Failed", failed)
    st.markdown("---")

    # ── Filter bar ──────────────────────────────────────────────────────
    col1, col2 = st.columns(2)
    with col1:
        status_filter = st.selectbox(
            "Filter by status",
            ["All", "completed", "partially_completed", "failed", "pending"],
            key="hist_status"
        )
    with col2:
        search = st.text_input("Search task text", placeholder="Type to filter…", key="hist_search")

    filtered = runs
    if status_filter != "All":
        filtered = [r for r in filtered if r["status"] == status_filter]
    if search:
        filtered = [r for r in filtered if search.lower() in r["task"].lower()]

    # ── Runs table ─────────────────────────────────────────────────────
    if not filtered:
        st.info("No runs match the current filter.")
        return

    df = pd.DataFrame([
        {
            "ID": r["id"][:8],
            "Task": r["task"][:70],
            "Model": r.get("model", "—"),
            "Status": r["status"],
            "Steps": r.get("steps_taken", 0),
            "Duration (s)": r.get("duration_s", "—"),
            "Created": r.get("created_at", "")[:16].replace("T", " "),
        }
        for r in filtered
    ])
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.markdown("---")

    # ── Detailed inspection ────────────────────────────────────────────
    st.markdown("### Inspect Run")
    run_labels = {f"{r['task'][:60]} — {r['created_at'][:16]}": r["id"] for r in filtered}
    selected_label = st.selectbox("Select run to inspect", list(run_labels.keys()), key="hist_inspect")
    run_id = run_labels[selected_label]
    run = db.get_run(run_id)

    if run:
        col1, col2 = st.columns(2)
        with col1:
            st.markdown(f"**Task:** {run['task']}")
            st.markdown(f"**Model:** {run.get('model','—')}")
            st.markdown(f"**Status:** {run['status']}")
        with col2:
            st.markdown(f"**Steps:** {run.get('steps_taken',0)}")
            st.markdown(f"**Duration:** {run.get('duration_s','?')}s")
            st.markdown(f"**Created:** {run.get('created_at','')[:19]}")

        if run.get("result"):
            with st.expander("📋 Result"):
                st.markdown(run["result"])
        if run.get("error"):
            with st.expander("⚠ Error"):
                st.error(run["error"])

        # Trace events summary
        events = db.get_trace(run_id)
        if events:
            summary = TraceManager.event_summary(events)
            with st.expander(f"🔍 Trace ({len(events)} events)"):
                for et, count in sorted(summary.items(), key=lambda x: -x[1]):
                    st.markdown(f"- **{et}**: {count}")

        # Approvals
        approvals = db.get_approvals_for_run(run_id)
        if approvals:
            with st.expander(f"🔐 Approvals ({len(approvals)})"):
                for ap in approvals:
                    st.markdown(
                        f"- `{ap['tool_name']}` — {ap['risk_level']} — **{ap['status']}**"
                    )

        # Export
        col1, col2 = st.columns(2)
        with col1:
            trace_json = TraceManager.export_json(run_id)
            st.download_button(
                "⬇ Export Trace JSON",
                data=trace_json,
                file_name=f"trace_{run_id[:8]}.json",
                mime="application/json",
            )
        with col2:
            # Export run as markdown report
            report = _make_report(run, events, approvals)
            st.download_button(
                "⬇ Export Report MD",
                data=report,
                file_name=f"report_{run_id[:8]}.md",
                mime="text/markdown",
            )

    # ── Bulk export ────────────────────────────────────────────────────
    st.markdown("---")
    st.markdown("### Bulk Export")
    if st.button("⬇ Export All Runs CSV"):
        csv = pd.DataFrame(runs).to_csv(index=False)
        st.download_button(
            "Download CSV",
            data=csv,
            file_name="all_runs.csv",
            mime="text/csv",
        )


def _make_report(run: dict, events: list[dict], approvals: list[dict]) -> str:
    lines = [
        f"# TraceGuard Run Report",
        f"",
        f"**Task:** {run['task']}",
        f"**Model:** {run.get('model','—')}",
        f"**Status:** {run['status']}",
        f"**Steps:** {run.get('steps_taken',0)}",
        f"**Duration:** {run.get('duration_s','?')}s",
        f"**Created:** {run.get('created_at','')[:19]}",
        f"",
        f"## Result",
        f"",
        run.get("result") or run.get("error") or "No result",
        f"",
        f"## Execution Timeline",
        f"",
    ]
    for ev in events:
        lines.append(f"### {ev['event_type']} `{ev['ts'][:19]}`")
        for k, v in ev["data"].items():
            if k != "raw_response":
                lines.append(f"- **{k}:** {str(v)[:200]}")
        lines.append("")

    if approvals:
        lines += ["## Approvals", ""]
        for ap in approvals:
            lines.append(f"- `{ap['tool_name']}` ({ap['risk_level']}) — **{ap['status']}**")
        lines.append("")

    return "\n".join(lines)
