"""Settings page – configure agent, policy, and paths."""
from __future__ import annotations

import streamlit as st

from traceguard.config import settings, SAMPLES_DIR, DATA_DIR
from traceguard.database import db


def render():
    st.markdown("## Settings")
    st.markdown("---")

    st.markdown("### Agent Settings")
    col1, col2 = st.columns(2)
    with col1:
        new_max_steps = st.number_input(
            "Max steps per run", min_value=1, max_value=50,
            value=settings.max_steps, step=1,
        )
        settings.max_steps = new_max_steps
    with col2:
        new_max_retries = st.number_input(
            "Max retries per step", min_value=0, max_value=10,
            value=settings.max_retries, step=1,
        )
        settings.max_retries = new_max_retries

    st.markdown("### Policy Settings")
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

    st.markdown("### Paths")
    st.markdown(f"**Data directory:** `{DATA_DIR}`")
    st.markdown(f"**Samples directory:** `{SAMPLES_DIR}`")
    st.markdown(
        "**Allowed read directories:**\n" +
        "\n".join(f"- `{d}`" for d in settings.allowed_read_dirs)
    )

    st.markdown("---")
    st.markdown("### Danger Zone")
    if st.button("🗑 Clear All Run History", type="secondary"):
        st.session_state["confirm_clear"] = True

    if st.session_state.get("confirm_clear"):
        st.warning("This will permanently delete all runs, traces, and approval records.")
        col_yes, col_no = st.columns(2)
        with col_yes:
            if st.button("✅ Yes, delete everything", type="primary"):
                with db.get_conn() as conn:
                    conn.execute("DELETE FROM eval_results")
                    conn.execute("DELETE FROM approval_requests")
                    conn.execute("DELETE FROM trace_events")
                    conn.execute("DELETE FROM runs")
                    conn.commit()
                st.session_state.pop("confirm_clear", None)
                st.success("All history cleared.")
                st.rerun()
        with col_no:
            if st.button("❌ Cancel"):
                st.session_state.pop("confirm_clear", None)
                st.rerun()

    st.markdown("---")
    st.markdown("### About TraceGuard")
    st.markdown("""
**TraceGuard** — Autonomous Agent with Guardrails & Tracing

- **Version:** 1.0.0
- **LLM Provider:** Ollama (local inference)
- **Database:** SQLite
- **Framework:** Streamlit

> _Autonomous execution. Transparent decisions. Human control._
    """)
