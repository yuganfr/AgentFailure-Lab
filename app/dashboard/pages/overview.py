"""Overview page for AgentFailure Lab Dashboard."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from typing import Dict, Any, List, Optional

from app.storage.database import (
    experiment_repo, run_repo, metrics_repo,
    fault_log_repo, recovery_log_repo
)
from app.evaluation.metrics import ExperimentEvaluator
from app.models import ExperimentId


def render_overview():
    """Render the overview dashboard page."""
    st.title("📊 AgentFailure Lab - Overview")
    st.markdown("""
    Welcome to the AgentFailure Lab research dashboard. This framework enables systematic testing
    of autonomous AI agent reliability through controlled fault injection and recovery analysis.
    """)

    # Get experiments
    experiments = experiment_repo.list(limit=20)

    if not experiments:
        st.info("No experiments found. Create your first experiment on the 'Create Experiment' page.")
        return

    # Experiment selector
    col1, col2 = st.columns([3, 1])
    with col1:
        exp_options = {f"{exp.name} ({exp.id[:8]})": exp.id for exp in experiments}
        selected_exp_name = st.selectbox("Select Experiment", list(exp_options.keys()))
        selected_exp_id = exp_options[selected_exp_name]
    with col2:
        st.metric("Total Experiments", len(experiments))

    # Get experiment details
    exp_model = experiment_repo.get(selected_exp_id)
    if not exp_model:
        st.error("Experiment not found")
        return

    # Experiment info
    st.subheader(f"📋 {exp_model.name}")
    st.write(exp_model.description)

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Status", exp_model.status.capitalize())
    with col2:
        st.metric("Created", exp_model.created_at.strftime("%Y-%m-%d %H:%M") if exp_model.created_at else "N/A")
    with col3:
        runs = run_repo.list_by_experiment(selected_exp_id)
        st.metric("Total Runs", len(runs))
    with col4:
        if exp_model.completed_at and exp_model.created_at:
            duration = (exp_model.completed_at - exp_model.created_at).total_seconds()
            st.metric("Duration", f"{duration:.1f}s")

    # Run comparison metrics
    evaluator = ExperimentEvaluator()
    comparison_data = evaluator.get_comparison_data(ExperimentId(value=selected_exp_id))

    if not comparison_data:
        st.warning("No evaluation data available. Run the experiment to generate metrics.")
        return

    # Summary metrics table
    st.subheader("📈 Configuration Comparison")
    summary_rows = []
    for config_name, metrics in comparison_data.items():
        summary_rows.append({
            "Configuration": config_name,
            "Total Runs": metrics["total_runs"],
            "Success Rate": f"{metrics['task_success_rate']*100:.1f}%",
            "Failure Detection": f"{metrics['failure_detection_rate']*100:.1f}%",
            "Recovery Success": f"{metrics['recovery_success_rate']*100:.1f}%",
            "Avg Latency (ms)": f"{metrics['mean_task_latency_ms']:.1f}",
            "Avg Tool Calls": f"{metrics['mean_tool_calls']:.1f}",
            "False Recovery Rate": f"{metrics['false_recovery_rate']*100:.1f}%",
            "Graceful Failure": f"{metrics['graceful_failure_rate']*100:.1f}%"
        })

    df_summary = pd.DataFrame(summary_rows)
    st.dataframe(df_summary, use_container_width=True)

    # Visualizations
    col1, col2 = st.columns(2)

    with col1:
        # Success rate comparison
        fig_success = px.bar(
            df_summary,
            x="Configuration",
            y="Success Rate",
            title="Task Success Rate by Configuration",
            color="Configuration",
            text="Success Rate"
        )
        fig_success.update_traces(textposition='outside')
        fig_success.update_layout(showlegend=False, yaxis_range=[0, 110])
        st.plotly_chart(fig_success, use_container_width=True)

    with col2:
        # Latency comparison
        df_latency = df_summary.copy()
        df_latency["Avg Latency (ms)"] = df_latency["Avg Latency (ms)"].astype(float)
        fig_latency = px.bar(
            df_latency,
            x="Configuration",
            y="Avg Latency (ms)",
            title="Average Task Latency by Configuration",
            color="Configuration",
            text="Avg Latency (ms)"
        )
        fig_latency.update_traces(textposition='outside')
        fig_latency.update_layout(showlegend=False)
        st.plotly_chart(fig_latency, use_container_width=True)

    # Recovery analysis
    col3, col4 = st.columns(2)

    with col3:
        # Failure detection vs recovery
        fig_recovery = px.scatter(
            df_summary,
            x="Failure Detection",
            y="Recovery Success",
            size="Total Runs",
            color="Configuration",
            hover_data=["Avg Latency (ms)", "False Recovery Rate"],
            title="Failure Detection vs Recovery Success"
        )
        st.plotly_chart(fig_recovery, use_container_width=True)

    with col4:
        # Failure propagation
        fig_prop = px.bar(
            df_summary,
            x="Configuration",
            y="False Recovery Rate",
            title="False Recovery Rate by Configuration",
            color="Configuration"
        )
        fig_prop.update_layout(showlegend=False)
        st.plotly_chart(fig_prop, use_container_width=True)

    # Confidence intervals
    st.subheader("📊 Statistical Confidence (95% CI)")
    ci_data = []
    for config_name, metrics in comparison_data.items():
        if metrics.get("confidence_interval"):
            ci = metrics["confidence_interval"]
            ci_data.append({
                "Configuration": config_name,
                "Mean": f"{ci['mean']*100:.1f}%",
                "Lower": f"{ci['lower']*100:.1f}%",
                "Upper": f"{ci['upper']*100:.1f}%"
            })

    if ci_data:
        df_ci = pd.DataFrame(ci_data)
        st.dataframe(df_ci, use_container_width=True)

        # CI visualization
        fig_ci = go.Figure()
        for _, row in df_ci.iterrows():
            fig_ci.add_trace(go.Scatter(
                x=[row["Configuration"], row["Configuration"]],
                y=[float(row["Lower"].rstrip('%')), float(row["Upper"].rstrip('%'))],
                mode='lines+markers',
                name=row["Configuration"],
                line=dict(width=3),
                marker=dict(size=10)
            ))
        fig_ci.update_layout(title="95% Confidence Intervals for Task Success Rate",
                           yaxis_title="Success Rate (%)")
        st.plotly_chart(fig_ci, use_container_width=True)
    else:
        st.info("Run more repetitions to compute confidence intervals.")


if __name__ == "__main__":
    render_overview()