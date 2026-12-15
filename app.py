"""
TraceGuard – Main Streamlit Entry Point
Autonomous execution. Transparent decisions. Human control.
"""
from __future__ import annotations

import streamlit as st

# ── Page config must be first Streamlit call ──────────────────────────────
st.set_page_config(
    page_title="TraceGuard",
    page_icon="🛡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Bootstrap DB ──────────────────────────────────────────────────────────
from traceguard.database.db import init_db
init_db()

# ── Styles ────────────────────────────────────────────────────────────────
from ui.styles import GLOBAL_CSS
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

# ── Page imports ──────────────────────────────────────────────────────────
from ui.pages import overview, workspace, traces, guardrails, evaluations, history, tools_models, settings as settings_page

# ── Navigation ────────────────────────────────────────────────────────────
PAGES = {
    "Overview": ("📊", overview.render),
    "Agent Workspace": ("🤖", workspace.render),
    "Execution Traces": ("🔍", traces.render),
    "Guardrails & Approvals": ("🔐", guardrails.render),
    "Evaluations": ("📈", evaluations.render),
    "Experiment History": ("📂", history.render),
    "Tools & Models": ("🔧", tools_models.render),
    "Settings": ("⚙", settings_page.render),
}

with st.sidebar:
    st.markdown(
        '<div style="padding: 12px 4px 20px;">'
        '<div style="font-size:1.3rem;font-weight:700;color:#e2e8f0;">🛡 TraceGuard</div>'
        '<div style="font-size:0.72rem;color:#64748b;margin-top:2px;">'
        'Autonomous · Transparent · Controlled'
        '</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    # Determine current page
    if "current_page" not in st.session_state:
        st.session_state["current_page"] = "Overview"

    for name, (icon, _) in PAGES.items():
        is_active = st.session_state["current_page"] == name
        label = f"{icon}  {name}"
        if st.button(label, key=f"nav_{name}", use_container_width=True,
                     type="primary" if is_active else "secondary"):
            st.session_state["current_page"] = name
            st.rerun()

    st.markdown("---")
    # Pending approvals badge in sidebar
    from traceguard.database import db
    pending_count = len(db.get_pending_approvals())
    if pending_count > 0:
        st.markdown(
            f'<div style="background:#1e1a0f;border:1px solid #f59e0b40;border-radius:8px;'
            f'padding:8px 12px;font-size:0.82rem;color:#f59e0b;">'
            f'⚠ {pending_count} pending approval(s)'
            f'</div>',
            unsafe_allow_html=True,
        )

# ── Render current page ────────────────────────────────────────────────────
current_page = st.session_state.get("current_page", "Overview")
_, render_fn = PAGES[current_page]
render_fn()
