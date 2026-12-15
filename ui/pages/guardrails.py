"""Guardrails & Approvals page – review pending, approved, rejected actions."""
from __future__ import annotations
import json

import streamlit as st

from traceguard.database import db
from traceguard.policy.engine import PolicyEngine
from traceguard.tools.registry import get_registry
from ui.styles import status_badge, risk_badge


def render():
    st.markdown("## Guardrails & Approvals")
    st.markdown("---")

    # ── Summary row ────────────────────────────────────────────────────
    all_approvals = db.get_pending_approvals()
    from traceguard.tools.registry import get_registry as _gr
    from traceguard.config import settings as _s
    with st.container():
        c1, c2, c3 = st.columns(3)
        c1.metric("Pending Approvals", len(all_approvals))
        c2.metric("Registered Tools", len(_gr().names()))
        c3.metric("Approval Mode", "Manual" if _s.require_approval_medium else "Auto")

    st.markdown("---")

    # ── Pending approvals ──────────────────────────────────────────────
    if all_approvals:
        st.markdown("### ⚠ Pending Actions")
        for req in all_approvals:
            with st.container():
                st.markdown(
                    f'<div class="approval-card">'
                    f'<div class="approval-title">🔐 {req["tool_name"]} '
                    + risk_badge(req["risk_level"]) +
                    f'</div>'
                    f'<div style="font-size:0.82rem;color:#94a3b8;margin-top:6px;">'
                    f'{req["reason"]}'
                    f'</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                st.markdown("**Arguments:**")
                args = req["tool_args"]
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except Exception:
                        pass
                st.json(args)

                col1, col2, col3 = st.columns([1, 1, 4])
                policy = PolicyEngine()
                with col1:
                    if st.button("✅ Approve", key=f"approve_{req['id']}"):
                        policy.record_approval_decision(req["id"], True)
                        # Resume the run if it's still in session
                        run = st.session_state.get("current_run")
                        if run and getattr(run, "pending_approval_id", None) == req["id"]:
                            run.resume_after_approval(True)
                        st.success("Approved")
                        st.rerun()
                with col2:
                    if st.button("❌ Reject", key=f"reject_{req['id']}"):
                        policy.record_approval_decision(req["id"], False)
                        run = st.session_state.get("current_run")
                        if run and getattr(run, "pending_approval_id", None) == req["id"]:
                            run.resume_after_approval(False)
                        st.error("Rejected")
                        st.rerun()
                st.markdown("---")
    else:
        st.info("No pending approvals.")

    # ── Policy rules summary ───────────────────────────────────────────
    st.markdown("### Policy Rules")
    registry = get_registry()

    for tool in registry.all_tools():
        defn = tool.definition
        risk = defn.risk_level.value
        badge = risk_badge(risk)
        st.markdown(
            f'<div class="tool-card">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;">'
            f'<span class="tool-name">{defn.name}</span>'
            f'{badge}'
            f'</div>'
            f'<div class="tool-desc">{defn.description}</div>'
            f'<div style="font-size:0.76rem;color:#64748b;margin-top:6px;">'
            + (
                "✅ Auto-permitted" if risk == "low" else
                "⚠ Requires human approval" if risk == "medium" else
                "🚫 Blocked by default"
            ) +
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.markdown("---")
    st.markdown("### Settings")
    from traceguard.config import settings
    col1, col2 = st.columns(2)
    with col1:
        new_med = st.toggle(
            "Require approval for medium-risk tools",
            value=settings.require_approval_medium,
        )
        settings.require_approval_medium = new_med
    with col2:
        new_high = st.toggle(
            "Block high-risk tools",
            value=settings.block_high_risk,
        )
        settings.block_high_risk = new_high

    st.markdown("**Allowed file directories:**")
    for d in settings.allowed_read_dirs:
        st.code(d, language=None)
