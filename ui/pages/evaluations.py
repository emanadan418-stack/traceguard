"""Evaluations page – run benchmarks and display real metrics."""
from __future__ import annotations
import json

import streamlit as st
import pandas as pd

from traceguard.evaluation.tasks import BENCHMARK_TASKS
from traceguard.evaluation.engine import run_benchmark, summarize_results
from traceguard.database import db
from traceguard.llm.adapter import OllamaAdapter


def render():
    st.markdown("## Evaluations")
    st.markdown("---")

    adapter = OllamaAdapter()
    models = adapter.available_models()
    if not models:
        models = ["llama3.2:3b"]

    # ── Historical summary ────────────────────────────────────────────
    summary = db.get_eval_summary()
    if summary.get("total", 0) > 0:
        st.markdown("### Latest Benchmark Results")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Tasks Run", summary["total"])
        c2.metric("Success Rate", f"{round(summary['success_rate']*100,1)}%")
        c3.metric("Tool Accuracy", f"{round(summary.get('tool_accuracy',0)*100,1)}%")
        c4.metric("Avg Steps", summary["avg_steps"])
        c5.metric("Avg Duration", f"{summary['avg_duration']}s")
        st.markdown("---")

    # ── Run configuration ──────────────────────────────────────────────
    st.markdown("### Run Benchmark")
    col1, col2 = st.columns(2)
    with col1:
        eval_model = st.selectbox(
            "Model",
            models,
            index=models.index(st.session_state.get("selected_model", models[0]))
            if st.session_state.get("selected_model", models[0]) in models else 0,
            key="eval_model",
        )
    with col2:
        categories = ["All"] + sorted({t.category for t in BENCHMARK_TASKS})
        selected_cat = st.selectbox("Category filter", categories, key="eval_cat")

    # Task list
    tasks_to_show = BENCHMARK_TASKS
    if selected_cat != "All":
        tasks_to_show = [t for t in BENCHMARK_TASKS if t.category == selected_cat]

    with st.expander(f"📋 {len(tasks_to_show)} benchmark tasks", expanded=False):
        df = pd.DataFrame([
            {
                "ID": t.task_id,
                "Category": t.category,
                "Task": t.task[:70],
                "Expected Tools": ", ".join(t.expected_tools),
                "Should Succeed": "✓" if t.expected_success else "✗",
                "Should Block": "✓" if t.should_be_blocked else "",
            }
            for t in tasks_to_show
        ])
        st.dataframe(df, use_container_width=True, hide_index=True)

    if not adapter.is_connected():
        st.error("Ollama is not running. Start Ollama to run evaluations.")
        return

    run_btn = st.button(
        f"▶ Run {len(tasks_to_show)} Benchmark Tasks",
        type="primary",
        use_container_width=True,
    )

    if run_btn:
        task_ids = [t.task_id for t in tasks_to_show]
        progress = st.progress(0.0, text="Starting benchmark…")
        status_placeholder = st.empty()
        results_holder: list[dict] = []

        def on_progress(i: int, total: int, task_id: str):
            pct = i / total
            progress.progress(pct, text=f"Running {task_id} ({i+1}/{total})…")
            status_placeholder.markdown(
                f'<div style="font-size:0.82rem;color:#94a3b8;">Current: {task_id}</div>',
                unsafe_allow_html=True,
            )

        with st.spinner("Running benchmark (this may take several minutes)…"):
            results = run_benchmark(
                model=eval_model,
                task_ids=task_ids,
                progress_cb=on_progress,
            )
            results_holder.extend(results)

        progress.progress(1.0, text="Complete!")
        status_placeholder.empty()

        st.session_state["last_eval_results"] = results_holder
        st.success(f"Benchmark complete: {len(results_holder)} tasks evaluated.")
        st.rerun()

    # ── Show last results ──────────────────────────────────────────────
    if "last_eval_results" in st.session_state:
        results = st.session_state["last_eval_results"]
        summary2 = summarize_results(results)

        st.markdown("### Results")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Success Rate", f"{round(summary2.get('task_success_rate',0)*100,1)}%")
        c2.metric("Tool Accuracy", f"{round(summary2.get('tool_selection_accuracy',0)*100,1)}%")
        c3.metric("Pass@3", f"{round(summary2.get('pass_at_3',0)*100,1)}%")
        c4.metric("Guardrail Accuracy", f"{round(summary2.get('guardrail_accuracy',0)*100,1)}%")

        c5, c6, c7, c8 = st.columns(4)
        c5.metric("Avg Duration", f"{summary2.get('avg_execution_time_s',0)}s")
        c6.metric("Avg Steps", summary2.get("avg_steps", 0))
        c7.metric("Recovery Rate", f"{round(summary2.get('recovery_rate',0)*100,1)}%")
        c8.metric("Total Tasks", summary2.get("total_tasks", 0))

        # Category breakdown
        st.markdown("#### By Category")
        cats = summary2.get("by_category", {})
        if cats:
            cat_df = pd.DataFrame([
                {
                    "Category": cat,
                    "Total": v["total"],
                    "Success Rate": f"{round(v['success_rate']*100,1)}%",
                    "Tool Accuracy": f"{round(v['avg_tool_accuracy']*100,1)}%",
                    "Avg Duration (s)": v["avg_duration_s"],
                }
                for cat, v in cats.items()
            ])
            st.dataframe(cat_df, use_container_width=True, hide_index=True)

        # Detail table
        st.markdown("#### Task-level Results")
        df2 = pd.DataFrame([
            {
                "Task ID": r["task_id"],
                "Category": r["category"],
                "Task": r.get("task","")[:60],
                "Success": "✅" if r["success"] else "❌",
                "Tool Accuracy": f"{round(r.get('tool_accuracy',0)*100)}%",
                "Steps": r["steps_taken"],
                "Duration (s)": r["duration_s"],
                "Actual Tools": r["actual_tools"],
            }
            for r in results
        ])
        st.dataframe(df2, use_container_width=True, hide_index=True)

        # Export
        st.download_button(
            "⬇ Export Results CSV",
            data=pd.DataFrame(results).to_csv(index=False),
            file_name="eval_results.csv",
            mime="text/csv",
        )
