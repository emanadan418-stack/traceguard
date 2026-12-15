"""
Agent Workspace – the main task submission and execution screen.
Handles the full agent lifecycle including approval pauses.
"""
from __future__ import annotations
import json
import time
import uuid

import streamlit as st

from traceguard.agent.orchestrator import AgentRun, AgentStatus
from traceguard.llm.adapter import OllamaAdapter
from traceguard.database import db
from traceguard.config import settings
from ui.styles import status_badge, risk_badge


def _get_run() -> AgentRun | None:
    return st.session_state.get("current_run")


def _set_run(run: AgentRun | None):
    st.session_state["current_run"] = run


def render():
    st.markdown("## Agent Workspace")
    st.markdown("---")

    # ── Sidebar config ────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("### ⚙ Run Settings")
        adapter = OllamaAdapter()
        models = adapter.available_models()
        if not models:
            models = ["llama3.2:3b"]
        selected_model = st.selectbox(
            "Model", models,
            index=models.index(st.session_state.get("selected_model", models[0]))
            if st.session_state.get("selected_model", models[0]) in models else 0,
            key="ws_model",
        )
        st.session_state["selected_model"] = selected_model

        max_steps = st.slider("Max Steps", 1, 20, settings.max_steps, key="ws_max_steps")
        require_approval = st.toggle(
            "Require approval for file access",
            value=settings.require_approval_medium,
            key="ws_require_approval",
        )
        settings.require_approval_medium = require_approval
        settings.max_steps = max_steps

        st.markdown("---")
        if st.button("🗑 Clear Workspace", use_container_width=True):
            _set_run(None)
            st.rerun()

    run = _get_run()

    # ── If awaiting approval, show approval panel ─────────────────────
    if run and run.status == AgentStatus.AWAITING_APPROVAL:
        _render_approval_panel(run)
        return

    # ── If run is active, show progress ───────────────────────────────
    if run and run.status in (AgentStatus.EXECUTING, AgentStatus.PLANNING, AgentStatus.VERIFYING):
        _render_live_run(run)
        return

    # ── If run is done, show result ───────────────────────────────────
    done_statuses = (AgentStatus.COMPLETED, AgentStatus.FAILED,
                     AgentStatus.PARTIALLY_COMPLETED)
    if run and run.status in done_statuses:
        _render_result(run)
        st.markdown("---")
        if st.button("▶ New Task", use_container_width=True):
            _set_run(None)
            st.rerun()
        return

    # ── Task submission form ──────────────────────────────────────────
    _render_submission_form(selected_model)


def _render_submission_form(model: str):
    st.markdown("### Submit a Task")

    example_tasks = [
        "Calculate 15% of 2500 and then compute the square root of the result",
        "Count the words in this sentence: 'The autonomous agent completed all tasks'",
        "Validate this JSON: {\"status\": \"ok\", \"count\": 42}",
        "Analyze the sales.csv file and show statistics",
        "Calculate the area of a rectangle 12.5 by 8.3",
    ]

    with st.expander("💡 Example tasks", expanded=False):
        for et in example_tasks:
            if st.button(et, key=f"ex_{et[:20]}", use_container_width=True):
                st.session_state["task_input"] = et
                st.rerun()

    task = st.text_area(
        "Task description",
        value=st.session_state.get("task_input", ""),
        height=100,
        placeholder="Describe a task for the agent to execute autonomously…",
        key="task_input_area",
    )

    col1, col2 = st.columns([3, 1])
    with col1:
        submit = st.button("▶ Run Agent", type="primary", use_container_width=True)
    with col2:
        st.markdown(
            f'<div style="padding-top:8px;text-align:right;color:#94a3b8;font-size:0.8rem;">'
            f'Model: <strong>{model}</strong></div>',
            unsafe_allow_html=True,
        )

    if submit:
        if not task or not task.strip():
            st.warning("Please enter a task description.")
            return
        # Launch agent
        run_id = str(uuid.uuid4())
        events: list[dict] = []

        def on_event(event_type: str, data: dict):
            events.append({"type": event_type, "data": data})

        run = AgentRun(
            run_id=run_id,
            task=task.strip(),
            model=model,
            on_event=on_event,
        )
        _set_run(run)
        st.session_state["run_events"] = events
        with st.spinner("Agent is working…"):
            run.start()
        st.rerun()


def _render_live_run(run: AgentRun):
    st.markdown(f"### Running: `{run.task[:80]}`")
    badge = status_badge(run.status)
    st.markdown(badge, unsafe_allow_html=True)
    st.markdown("")

    # Plan display
    if run.plan:
        st.markdown("#### Execution Plan")
        for i, step in enumerate(run.plan):
            icon = "✅" if i < run.current_step else ("▶" if i == run.current_step else "○")
            tool_tag = (
                f'<code style="background:#1a1d27;padding:1px 6px;border-radius:4px;font-size:0.76rem;">'
                f'{step.get("tool","—")}</code>'
                if step.get("tool") else ""
            )
            st.markdown(
                f'<div style="margin:4px 0;color:{"#10b981" if i < run.current_step else "#e2e8f0"};">'
                f'{icon} <strong>Step {i+1}:</strong> {step.get("description","")[:100]} {tool_tag}</div>',
                unsafe_allow_html=True,
            )

    # Completed steps
    if run.step_results:
        st.markdown("#### Step Results")
        for sr in run.step_results:
            ok = "error" not in sr
            color = "#10b981" if ok else "#ef4444"
            icon = "✓" if ok else "✗"
            st.markdown(
                f'<div class="event-row">'
                f'<span style="color:{color};font-weight:600;">{icon} Step {sr["step"]+1}</span> '
                f'— tool: <code>{sr.get("tool","—")}</code><br>'
                f'<span class="event-data">'
                + (str(sr.get("output",""))[:300] if ok else f'Error: {sr.get("error","")}') +
                f'</span></div>',
                unsafe_allow_html=True,
            )


def _render_result(run: AgentRun):
    if run.status == AgentStatus.COMPLETED:
        icon, color, label = "✅", "#10b981", "Completed"
    elif run.status == AgentStatus.PARTIALLY_COMPLETED:
        icon, color, label = "⚠", "#f59e0b", "Partially Completed"
    else:
        icon, color, label = "❌", "#ef4444", "Failed"

    st.markdown(
        f'<div style="background:#1a1d27;border:1px solid {color}40;border-radius:12px;padding:20px 24px;">'
        f'<div style="font-size:1.1rem;font-weight:600;color:{color};margin-bottom:12px;">'
        f'{icon} Task {label}'
        f'</div>'
        f'<div style="color:#e2e8f0;line-height:1.6;">'
        + (run.result or run.error or "No result") +
        f'</div></div>',
        unsafe_allow_html=True,
    )
    st.markdown("")

    # Stats row
    col1, col2, col3 = st.columns(3)
    col1.metric("Steps Taken", run.current_step)
    col2.metric("Duration", f"{run._duration():.1f}s")
    conf = getattr(run, "confidence", None)
    col3.metric("Confidence", f"{round(conf*100)}%" if conf is not None else run.status.capitalize())

    # Plan summary
    if run.plan:
        st.markdown("#### Plan & Results")
        for i, step in enumerate(run.plan):
            sr = next((r for r in run.step_results if r["step"] == i), None)
            if sr:
                ok = "error" not in sr
                icon2 = "✅" if ok else "❌"
                output_preview = str(sr.get("output",""))[:200] if ok else f'Error: {sr.get("error","")}'
                with st.expander(f"{icon2} Step {i+1}: {step.get('description','')[:60]}"):
                    st.markdown(f"**Tool:** `{sr.get('tool','—')}`")
                    st.code(output_preview, language=None)
            else:
                with st.expander(f"○ Step {i+1}: {step.get('description','')[:60]}"):
                    st.markdown("*Step was not executed*")

    # View trace button
    if st.button("🔍 View Full Trace", use_container_width=False):
        st.session_state["trace_run_id"] = run.run_id
        st.session_state["current_page"] = "Execution Traces"
        st.rerun()


def _render_approval_panel(run: AgentRun):
    approval = db.get_approval(run.pending_approval_id) if run.pending_approval_id else None

    st.markdown("### ⚠ Human Approval Required")
    st.markdown(
        '<div class="approval-card">'
        '<div class="approval-title">🔐 Agent is requesting permission to perform a medium-risk action</div>'
        '</div>',
        unsafe_allow_html=True,
    )
    st.markdown("")

    if approval:
        col1, col2 = st.columns(2)
        with col1:
            st.markdown(f"**Tool:** `{approval['tool_name']}`")
            st.markdown(f"**Risk Level:** {risk_badge(approval['risk_level'])}", unsafe_allow_html=True)
        with col2:
            st.markdown(f"**Reason:** {approval['reason']}")

        st.markdown("**Arguments:**")
        st.json(approval["tool_args"])
    else:
        st.markdown(f"**Tool:** `{run.pending_tool}`")
        st.json(run.pending_args)

    st.markdown("---")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("✅ Approve", type="primary", use_container_width=True):
            if approval:
                from traceguard.policy.engine import PolicyEngine
                PolicyEngine().record_approval_decision(approval["id"], True)
            run.resume_after_approval(True)
            st.rerun()
    with col2:
        if st.button("❌ Reject", use_container_width=True):
            if approval:
                from traceguard.policy.engine import PolicyEngine
                PolicyEngine().record_approval_decision(approval["id"], False)
            run.resume_after_approval(False)
            st.rerun()
