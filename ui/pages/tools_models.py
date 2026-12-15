"""Tools & Models page – registry view, model info, quick tool test."""
from __future__ import annotations
import json

import streamlit as st

from traceguard.tools.registry import get_registry
from traceguard.tools.executor import ToolExecutor
from traceguard.llm.adapter import OllamaAdapter
from ui.styles import risk_badge


def render():
    st.markdown("## Tools & Models")
    st.markdown("---")

    tab1, tab2 = st.tabs(["🔧 Tool Registry", "🤖 Ollama Models"])

    with tab1:
        registry = get_registry()
        executor = ToolExecutor()

        st.markdown(f"### Registered Tools ({len(registry.names())})")
        for tool in registry.all_tools():
            defn = tool.definition
            with st.expander(f"**{defn.name}** — {risk_badge(defn.risk_level.value)}", expanded=False):
                st.markdown(f"**Description:** {defn.description}")
                st.markdown(f"**Risk Level:** {risk_badge(defn.risk_level.value)}", unsafe_allow_html=True)
                st.markdown("**Input Schema:**")
                st.json(defn.parameters)

                # Quick test panel
                st.markdown("**Quick Test:**")
                args_input = st.text_area(
                    "Arguments (JSON)",
                    value="{}",
                    key=f"test_args_{defn.name}",
                    height=80,
                )
                if st.button(f"▶ Test {defn.name}", key=f"test_btn_{defn.name}"):
                    try:
                        args = json.loads(args_input)
                        result = executor.run(defn.name, args)
                        if result.success:
                            st.success("Success")
                            st.json(result.output)
                        else:
                            st.error(f"Failed: {result.error}")
                    except json.JSONDecodeError as e:
                        st.error(f"Invalid JSON: {e}")

    with tab2:
        adapter = OllamaAdapter()
        st.markdown("### Ollama Status")
        connected = adapter.is_connected()
        if connected:
            st.success("🟢 Ollama is running")
        else:
            st.error("🔴 Ollama is not running. Start it with: `ollama serve`")

        if connected:
            models = adapter.available_models()
            st.markdown(f"### Available Models ({len(models)})")
            for m in models:
                st.markdown(
                    f'<div class="tool-card">'
                    f'<span class="tool-name">{m}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            st.markdown("---")
            st.markdown("### Select Default Model")
            if models:
                default = st.selectbox(
                    "Default model for agent runs",
                    models,
                    index=models.index(st.session_state.get("selected_model", models[0]))
                    if st.session_state.get("selected_model", models[0]) in models else 0,
                )
                if st.button("Set as default"):
                    st.session_state["selected_model"] = default
                    from traceguard.database import db
                    db.set_setting("default_model", default)
                    st.success(f"Default model set to {default}")
