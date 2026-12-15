"""Overview page – system status, stats, recent runs, pending approvals."""
from __future__ import annotations
import streamlit as st
from datetime import datetime

from traceguard.database import db
from traceguard.llm.adapter import OllamaAdapter
from ui.styles import status_badge, risk_badge


def render():
    st.markdown("## Overview")
    st.markdown("---")

    # ── Live status row ────────────────────────────────────────────────
    adapter = OllamaAdapter()
    connected = adapter.is_connected()
    models = adapter.available_models() if connected else []
    model = st.session_state.get("selected_model", "llama3.2:3b")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        icon = "🟢" if connected else "🔴"
        st.metric("Ollama Status", f"{icon} {'Online' if connected else 'Offline'}")
    with col2:
        st.metric("Active Model", model)
    with col3:
        total = db.count_runs()
        st.metric("Total Runs", total)
    with col4:
        completed = db.count_runs("completed")
        rate = f"{round(completed / total * 100)}%" if total else "—"
        st.metric("Success Rate", rate)

    st.markdown("---")

    # ── Pending approvals alert ────────────────────────────────────────
    pending = db.get_pending_approvals()
    if pending:
        st.markdown(
            f'<div class="approval-card">'
            f'<span class="approval-title">⚠️  {len(pending)} action(s) waiting for your approval</span>'
            f'<br><small style="color:#94a3b8">Go to <strong>Guardrails & Approvals</strong> to review.</small>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.markdown("")

    # ── Recent runs ────────────────────────────────────────────────────
    st.markdown("### Recent Activity")
    runs = db.list_runs(limit=10)
    if not runs:
        st.markdown(
            '<p style="color:#64748b;font-size:0.9rem;">No runs yet. '
            'Go to <strong>Agent Workspace</strong> to submit a task.</p>',
            unsafe_allow_html=True,
        )
    else:
        for run in runs:
            ts = run.get("created_at", "")[:16].replace("T", " ")
            badge = status_badge(run.get("status", ""))
            st.markdown(
                f'<div class="tool-card" style="margin-bottom:8px;">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;">'
                f'<span class="tool-name">{run["task"][:80]}</span>'
                f'{badge}'
                f'</div>'
                f'<div style="font-size:0.76rem;color:#64748b;margin-top:4px;">'
                f'{ts} &nbsp;·&nbsp; {run.get("model","—")} &nbsp;·&nbsp; '
                f'{run.get("steps_taken",0)} steps &nbsp;·&nbsp; '
                f'{run.get("duration_s","—")}s'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown("---")

    # ── Eval summary strip ─────────────────────────────────────────────
    summary = db.get_eval_summary()
    if summary.get("total", 0) > 0:
        st.markdown("### Evaluation Summary")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Eval Tasks Run", summary["total"])
        c2.metric("Eval Success Rate", f"{round(summary['success_rate']*100,1)}%")
        c3.metric("Avg Steps", summary["avg_steps"])
        c4.metric("Avg Duration", f"{summary['avg_duration']}s")

    # ── Model list ────────────────────────────────────────────────────
    if connected and models:
        st.markdown("### Available Ollama Models")
        st.markdown(
            " &nbsp;·&nbsp; ".join(
                f'<code style="background:#1a1d27;padding:2px 7px;border-radius:4px;font-size:0.8rem;">{m}</code>'
                for m in models
            ),
            unsafe_allow_html=True,
        )
