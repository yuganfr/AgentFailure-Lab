"""Execution Traces page for AgentFailure Lab Dashboard."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from typing import Dict, Any, List, Optional

from app.storage.database import experiment_repo, run_repo
from app.models import TaskStatus


def render_execution_traces():
    """Render the execution traces page."""
    st.title("🔍 Execution Traces")
    st.markdown("Inspect detailed execution traces for individual runs.")

    # Get experiments
    experiments = experiment_repo.list(limit=50)

    if not experiments:
        st.info("No experiments found.")
        return

    # Experiment selector
    exp_options = {f"{exp.name} ({exp.id[:8]})": exp.id for exp in experiments}
    selected_exp_name = st.selectbox("Select Experiment", list(exp_options.keys()))
    selected_exp_id = exp_options[selected_exp_name]

    # Get runs
    runs = run_repo.list_by_experiment(selected_exp_id)

    if not runs:
        st.warning("No runs found for this experiment.")
        return

    # Run selector with details
    st.subheader("🏃 Select Run")
    run_options = {}
    for run in runs:
        trace = run.trace_json
        if trace:
            events = trace.get("events", [])
            status = trace.get("final_status", run.status)
            steps = len(events)
        else:
            steps = 0
            status = run.status

        label = f"{run.id[:8]} | {run.architecture} | {run.recovery_mode} | {run.fault_category or 'none'} | {status} | {steps} steps"
        run_options[label] = run.id

    selected_run_label = st.selectbox("Select Run", list(run_options.keys()))
    selected_run_id = run_options[selected_run_label]

    # Get selected run
    selected_run = next((r for r in runs if r.id == selected_run_id), None)
    if not selected_run:
        st.error("Run not found")
        return

    # Display trace
    trace = selected_run.trace_json
    if not trace:
        st.warning("No trace data available for this run.")
        return

    events = trace.get("events", [])
    final_status = trace.get("final_status", "unknown")

    # Run summary
    st.subheader(f"📊 Run Summary: {selected_run_id[:8]}")
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric("Final Status", final_status.capitalize())
    with col2:
        st.metric("Total Steps", len(events))
    with col3:
        st.metric("Total Latency", f"{trace.get('total_latency_ms', 0):.1f} ms")
    with col4:
        st.metric("Recovery Attempts", trace.get("recovery_attempts", 0))
    with col5:
        st.metric("Successful Recoveries", trace.get("successful_recoveries", 0))

    # Architecture info
    col1, col2, col3 = st.columns(3)
    with col1:
        st.info(f"**Architecture:** {selected_run.architecture}")
    with col2:
        st.info(f"**Recovery Mode:** {selected_run.recovery_mode}")
    with col3:
        st.info(f"**Fault:** {selected_run.fault_category or 'none'}")

    # Events table
    st.subheader("📋 Execution Events")
    event_data = []
    for event in events:
        event_data.append({
            "Step": event.get("step_number", 0),
            "Tool": event.get("tool_name", ""),
            "Status": event.get("status", ""),
            "Latency (ms)": f"{event.get('latency_ms', 0):.1f}",
            "Error": event.get("error_detected", ""),
            "Recovery": event.get("recovery_action", ""),
            "Recovery Success": "✅" if event.get("recovery_success") else ("❌" if event.get("recovery_success") is False else ""),
            "Fault Injected": event.get("fault_injected", {}).get("category", "") if event.get("fault_injected") else ""
        })

    if event_data:
        df_events = pd.DataFrame(event_data)
        st.dataframe(df_events, use_container_width=True)

        # Timeline visualization
        st.subheader("⏱️ Execution Timeline")
        timeline_data = []
        for event in events:
            timeline_data.append({
                "Step": event.get("step_number", 0),
                "Tool": event.get("tool_name", ""),
                "Start": event.get("start_timestamp", ""),
                "End": event.get("end_timestamp", ""),
                "Latency": event.get("latency_ms", 0),
                "Status": event.get("status", ""),
                "Error": event.get("error_detected", "")
            })

        df_timeline = pd.DataFrame(timeline_data)

        # Gantt-like chart
        fig = px.timeline(df_timeline, x_start="Start", x_end="End", y="Tool",
                         color="Status", hover_data=["Step", "Latency", "Error"],
                         title="Execution Timeline")
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(fig, use_container_width=True)

        # Latency per step
        fig = px.bar(df_timeline, x="Step", y="Latency", color="Status",
                    hover_data=["Tool", "Error"],
                    title="Latency per Step")
        st.plotly_chart(fig, use_container_width=True)

        # Status distribution
        status_counts = df_timeline["Status"].value_counts().reset_index()
        status_counts.columns = ["Status", "Count"]
        fig = px.pie(status_counts, values="Count", names="Status", title="Step Status Distribution")
        st.plotly_chart(fig, use_container_width=True)

    # Recovery details
    recovery_events = [e for e in events if e.get("recovery_action")]
    if recovery_events:
        st.subheader("🔄 Recovery Details")
        recovery_data = []
        for event in recovery_events:
            recovery_data.append({
                "Step": event.get("step_number"),
                "Tool": event.get("tool_name"),
                "Error": event.get("error_detected"),
                "Recovery Action": event.get("recovery_action"),
                "Success": "✅" if event.get("recovery_success") else "❌",
                "Latency (ms)": f"{event.get('latency_ms', 0):.1f}"
            })
        st.dataframe(pd.DataFrame(recovery_data), use_container_width=True)

    # Fault injection details
    fault_events = [e for e in events if e.get("fault_injected")]
    if fault_events:
        st.subheader("💥 Fault Injection Details")
        fault_data = []
        for event in fault_events:
            fault = event.get("fault_injected", {})
            fault_data.append({
                "Step": event.get("step_number"),
                "Tool": event.get("tool_name"),
                "Fault Category": fault.get("category", ""),
                "Severity": fault.get("severity", ""),
                "Probability": fault.get("probability", 1.0),
                "Target Stage": fault.get("target_stage", "")
            })
        st.dataframe(pd.DataFrame(fault_data), use_container_width=True)

    # Raw trace JSON
    with st.expander("📄 Raw Trace JSON"):
        st.json(trace)


if __name__ == "__main__":
    render_execution_traces()