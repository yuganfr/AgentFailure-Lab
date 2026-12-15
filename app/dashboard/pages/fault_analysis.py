"""Fault Analysis page for AgentFailure Lab Dashboard."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from typing import Dict, Any, List

from app.storage.database import experiment_repo, run_repo, fault_log_repo
from app.evaluation.metrics import ExperimentEvaluator
from app.models import ExperimentId


def render_fault_analysis():
    """Render the fault analysis page."""
    st.title("💥 Fault Injection Analysis")
    st.markdown("Analyze fault injection effectiveness and recovery behavior by fault category.")

    # Get experiments
    experiments = experiment_repo.list(limit=50)

    if not experiments:
        st.info("No experiments found.")
        return

    # Experiment selector
    exp_options = {f"{exp.name} ({exp.id[:8]})": exp.id for exp in experiments}
    selected_exp_name = st.selectbox("Select Experiment", list(exp_options.keys()))
    selected_exp_id = exp_options[selected_exp_name]

    # Get runs for this experiment
    runs = run_repo.list_by_experiment(selected_exp_id)

    if not runs:
        st.warning("No runs found for this experiment.")
        return

    # Fault injection logs
    st.subheader("📋 Fault Injection Logs")
    all_faults = []
    for run in runs:
        faults = fault_log_repo.get_by_run(run.id)
        for fault in faults:
            all_faults.append({
                "Run ID": run.id[:8],
                "Task": run.task_id[:8],
                "Architecture": run.architecture,
                "Recovery": run.recovery_mode,
                "Fault Category": fault.category,
                "Severity": fault.severity,
                "Tool": fault.tool_name,
                "Step": fault.step,
                "Timestamp": fault.timestamp
            })

    if all_faults:
        df_faults = pd.DataFrame(all_faults)

        # Summary metrics
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total Faults Injected", len(df_faults))
        with col2:
            st.metric("Unique Categories", df_faults["Fault Category"].nunique())
        with col3:
            st.metric("Unique Tools", df_faults["Tool"].nunique())
        with col4:
            st.metric("Runs with Faults", df_faults["Run ID"].nunique())

        # Fault distribution by category
        st.subheader("📊 Fault Distribution by Category")
        cat_counts = df_faults["Fault Category"].value_counts().reset_index()
        cat_counts.columns = ["Category", "Count"]

        col1, col2 = st.columns(2)
        with col1:
            fig = px.pie(cat_counts, values="Count", names="Category",
                        title="Fault Category Distribution")
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            fig = px.bar(cat_counts, x="Category", y="Count",
                        title="Fault Count by Category", color="Category")
            fig.update_layout(showlegend=False)
            st.plotly_chart(fig, use_container_width=True)

        # Faults by architecture and recovery
        st.subheader("🏗️ Faults by Architecture & Recovery Mode")
        arch_faults = df_faults.groupby(["Architecture", "Recovery", "Fault Category"]).size().reset_index(name="Count")
        fig = px.bar(arch_faults, x="Fault Category", y="Count", color="Architecture",
                    pattern_shape="Recovery", barmode="group",
                    title="Fault Injections by Architecture and Recovery")
        st.plotly_chart(fig, use_container_width=True)

        # Faults by tool
        st.subheader("🔧 Faults by Target Tool")
        tool_faults = df_faults.groupby(["Tool", "Fault Category"]).size().reset_index(name="Count")
        fig = px.bar(tool_faults, x="Tool", y="Count", color="Fault Category",
                    title="Fault Injections by Target Tool")
        st.plotly_chart(fig, use_container_width=True)

        # Severity distribution
        st.subheader("⚠️ Severity Distribution")
        sev_counts = df_faults["Severity"].value_counts().reset_index()
        sev_counts.columns = ["Severity", "Count"]
        fig = px.bar(sev_counts, x="Severity", y="Count", color="Severity",
                    title="Fault Severity Distribution",
                    category_orders={"Severity": ["low", "medium", "high", "critical"]})
        fig.update_layout(showlegend=False)
        st.plotly_chart(fig, use_container_width=True)

        # Detailed fault table
        with st.expander("📄 Detailed Fault Logs"):
            st.dataframe(df_faults.sort_values("Timestamp", ascending=False), use_container_width=True)
    else:
        st.info("No fault injection logs found. Run experiments with faults enabled.")

    # Recovery analysis by fault category
    st.divider()
    st.subheader("🔄 Recovery Analysis by Fault Category")

    evaluator = ExperimentEvaluator()
    comparison_data = evaluator.get_comparison_data(ExperimentId(value=selected_exp_id))

    if not comparison_data:
        st.warning("No comparison data available.")
        return

    # Group by fault category from run data
    fault_analysis = []
    for run in runs:
        if run.fault_category:
            # Get metrics for this run
            from app.storage.database import metrics_repo
            metrics = metrics_repo.get_run_metrics(run.id)
            if metrics:
                fault_analysis.append({
                    "Fault Category": run.fault_category,
                    "Architecture": run.architecture,
                    "Recovery Mode": run.recovery_mode,
                    "Task Success": metrics.task_success,
                    "Failure Detected": metrics.failure_detected,
                    "Recovery Attempted": metrics.recovery_attempted,
                    "Recovery Successful": metrics.recovery_successful,
                    "Recovery Latency (ms)": metrics.recovery_latency_ms,
                    "Task Latency (ms)": metrics.task_latency_ms
                })

    if fault_analysis:
        df_recovery = pd.DataFrame(fault_analysis)

        # Recovery success by fault category
        st.subheader("✅ Recovery Success Rate by Fault Category")
        recovery_by_fault = df_recovery.groupby(["Fault Category", "Architecture", "Recovery Mode"]).agg(
            Recovery_Success=("Recovery Successful", "mean"),
            Count=("Recovery Successful", "count")
        ).reset_index()

        fig = px.bar(recovery_by_fault, x="Fault Category", y="Recovery_Success",
                    color="Architecture", pattern_shape="Recovery Mode", barmode="group",
                    title="Recovery Success Rate by Fault Category")
        fig.update_layout(yaxis_tickformat=".0%")
        st.plotly_chart(fig, use_container_width=True)

        # Recovery latency by fault category
        st.subheader("⏱️ Recovery Latency by Fault Category")
        latency_by_fault = df_recovery[df_recovery["Recovery Latency (ms)"] > 0].groupby(
            ["Fault Category", "Architecture", "Recovery Mode"]
        ).agg(Mean_Latency=("Recovery Latency (ms)", "mean")).reset_index()

        fig = px.bar(latency_by_fault, x="Fault Category", y="Mean_Latency",
                    color="Architecture", pattern_shape="Recovery Mode", barmode="group",
                    title="Mean Recovery Latency by Fault Category (ms)")
        st.plotly_chart(fig, use_container_width=True)

        # Task success by fault category
        st.subheader("🎯 Task Success Rate by Fault Category")
        success_by_fault = df_recovery.groupby(["Fault Category", "Architecture", "Recovery Mode"]).agg(
            Success_Rate=("Task Success", "mean"),
            Count=("Task Success", "count")
        ).reset_index()

        fig = px.bar(success_by_fault, x="Fault Category", y="Success_Rate",
                    color="Architecture", pattern_shape="Recovery Mode", barmode="group",
                    title="Task Success Rate by Fault Category")
        fig.update_layout(yaxis_tickformat=".0%")
        st.plotly_chart(fig, use_container_width=True)

        # Detailed recovery table
        with st.expander("📄 Detailed Recovery Analysis"):
            st.dataframe(df_recovery, use_container_width=True)
    else:
        st.info("Run experiments with faults to see recovery analysis.")


if __name__ == "__main__":
    render_fault_analysis()