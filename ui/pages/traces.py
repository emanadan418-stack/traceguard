"""Execution Traces page – chronological timeline + detail inspection."""
from __future__ import annotations
import json

import streamlit as st
import pandas as pd

from traceguard.database import db
from traceguard.tracing.manager import TraceManager
from ui.styles import status_badge, risk_badge

EVENT_COLORS = {
    "TASK_SUBMITTED": "#6366f1",
    "PLAN_GENERATED": "#818cf8",
    "PLAN_VALIDATED": "#a5b4fc",
    "STEP_STARTED": "#38bdf8",
    "TOOL_SELECTED": "#0ea5e9",
    "POLICY_EVALUATED": "#f59e0b",
    "APPROVAL_REQUESTED": "#ef4444",
    "APPROVAL_RECEIVED": "#10b981",
    "TOOL_EXECUTING": "#22d3ee",
    "TOOL_COMPLETED": "#10b981",
    "TOOL_FAILED": "#ef4444",
    "STEP_COMPLETED": "#10b981",
    "STEP_FAILED": "#ef4444",
    "REPLANNING": "#f59e0b",
    "RETRY": "#fbbf24",
    "COMPLETION_CHECK": "#a3e635",
    "TASK_COMPLETED": "#10b981",
    "TASK_FAILED": "#ef4444",
    "AGENT_DECISION": "#6366f1",
}


def render():
    st.markdown("## Execution Traces")
    st.markdown("---")

    runs = db.list_runs(limit=100)
    if not runs:
        st.info("No runs yet. Submit a task in the Agent Workspace.")
        return

    # ── Run selector ──────────────────────────────────────────────────
    # Pre-select if coming from workspace
    preselect = st.session_state.pop("trace_run_id", None)
    run_options = {f"{r['task'][:60]} — {r['created_at'][:16]} [{r['status']}]": r["id"]
                   for r in runs}
    labels = list(run_options.keys())

    if preselect:
        default_idx = next((i for i, r in enumerate(runs) if r["id"] == preselect), 0)
    else:
        default_idx = 0

    selected_label = st.selectbox("Select run", labels, index=default_idx)
    run_id = run_options[selected_label]
    run = db.get_run(run_id)

    if not run:
        st.error("Run not found")
        return

    # ── Run header ────────────────────────────────────────────────────
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Status", run["status"].capitalize())
    col2.metric("Steps", run.get("steps_taken", 0))
    col3.metric("Duration", f"{run.get('duration_s','?')}s")
    col4.metric("Model", run.get("model", "—"))

    st.markdown(f"**Task:** {run['task']}")
    if run.get("result"):
        with st.expander("📋 Result", expanded=True):
            st.markdown(run["result"])

    st.markdown("---")

    # ── Event timeline ────────────────────────────────────────────────
    events = db.get_trace(run_id)
    if not events:
        st.info("No trace events recorded for this run.")
        return

    col_left, col_right = st.columns([3, 2])

    with col_left:
        st.markdown("### Timeline")
        for ev in events:
            color = EVENT_COLORS.get(ev["event_type"], "#64748b")
            ts = ev["ts"][:19].replace("T", " ")
            data = ev["data"]
            # Render event row
            st.markdown(
                f'<div class="event-row" style="border-left-color:{color};">'
                f'<div style="display:flex;justify-content:space-between;">'
                f'<span class="event-type" style="color:{color};">{ev["event_type"]}</span>'
                f'<span class="event-ts">{ts}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            # Show key data fields
            for k, v in data.items():
                if k in ("raw_response",):
                    continue
                val_str = str(v)[:200] if not isinstance(v, (dict, list)) else json.dumps(v)[:200]
                st.markdown(
                    f'<div class="event-data">'
                    f'<span style="color:#64748b;">{k}:</span> {val_str}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            st.markdown("</div>", unsafe_allow_html=True)

    with col_right:
        st.markdown("### Summary")
        summary = TraceManager.event_summary(events)
        df = pd.DataFrame(
            [{"Event Type": k, "Count": v} for k, v in sorted(summary.items(), key=lambda x: -x[1])]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.markdown("### Approvals")
        approvals = db.get_approvals_for_run(run_id)
        if approvals:
            for ap in approvals:
                st.markdown(
                    f'<div class="tool-card">'
                    f'<div class="tool-name">{ap["tool_name"]} '
                    + status_badge(ap["status"]) +
                    f'</div>'
                    f'<div class="tool-desc">{ap["reason"]}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
        else:
            st.markdown('<p style="color:#64748b;font-size:0.85rem;">No approvals for this run.</p>',
                        unsafe_allow_html=True)

        st.markdown("### Export")
        trace_json = TraceManager.export_json(run_id)
        st.download_button(
            "⬇ Download Trace JSON",
            data=trace_json,
            file_name=f"trace_{run_id[:8]}.json",
            mime="application/json",
        )
