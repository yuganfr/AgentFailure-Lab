"""Agent Comparison page for AgentFailure Lab Dashboard."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from typing import Dict, Any, List

from app.storage.database import experiment_repo
from app.evaluation.metrics import ExperimentEvaluator
from app.models import ExperimentId


def render_agent_comparison():
    """Render the agent comparison page."""
    st.title("🤖 Agent Architecture Comparison")
    st.markdown("Compare single-agent vs multi-agent architectures across different recovery modes.")

    # Get experiments
    experiments = experiment_repo.list(limit=50)

    if not experiments:
        st.info("No experiments found.")
        return

    # Experiment selector
    exp_options = {f"{exp.name} ({exp.id[:8]})": exp.id for exp in experiments}
    selected_exp_name = st.selectbox("Select Experiment", list(exp_options.keys()))
    selected_exp_id = exp_options[selected_exp_name]

    # Get comparison data
    evaluator = ExperimentEvaluator()
    comparison_data = evaluator.get_comparison_data(ExperimentId(value=selected_exp_id))

    if not comparison_data:
        st.warning("No comparison data available. Run the experiment first.")
        return

    # Configuration selector
    configs = list(comparison_data.keys())
    selected_configs = st.multiselect(
        "Select Configurations to Compare",
        configs,
        default=configs
    )

    if not selected_configs:
        st.info("Select at least one configuration")
        return

    # Filter data
    filtered_data = {k: v for k, v in comparison_data.items() if k in selected_configs}

    # Overview table
    st.subheader("📊 Metrics Overview")
    rows = []
    for config_name, metrics in filtered_data.items():
        rows.append({
            "Configuration": config_name,
            "Architecture": "Single Agent" if "Single" in config_name else "Multi Agent",
            "Recovery": "None" if "No Recovery" in config_name else "With Recovery",
            "Total Runs": metrics["total_runs"],
            "Success Rate": metrics["task_success_rate"],
            "Failure Detection": metrics["failure_detection_rate"],
            "Recovery Success": metrics["recovery_success_rate"],
            "Avg Latency (ms)": metrics["mean_task_latency_ms"],
            "Std Latency (ms)": metrics["std_task_latency_ms"],
            "Avg Tool Calls": metrics["mean_tool_calls"],
            "Avg Model Calls": metrics["mean_model_calls"],
            "Avg Retries": metrics["mean_retry_count"],
            "False Recovery": metrics["false_recovery_rate"],
            "Unnecessary Retry": metrics["unnecessary_retry_rate"],
            "Verification Success": metrics["verification_success_rate"],
            "Graceful Failure": metrics["graceful_failure_rate"],
            "Failure Propagation": metrics["mean_failure_propagation"]
        })

    df = pd.DataFrame(rows)
    st.dataframe(df.style.format({
        "Success Rate": "{:.1%}",
        "Failure Detection": "{:.1%}",
        "Recovery Success": "{:.1%}",
        "False Recovery": "{:.1%}",
        "Unnecessary Retry": "{:.1%}",
        "Verification Success": "{:.1%}",
        "Graceful Failure": "{:.1%}"
    }), use_container_width=True)

    # Visualizations
    st.subheader("📈 Comparative Visualizations")

    # 1. Success Rate Comparison
    col1, col2 = st.columns(2)
    with col1:
        fig = px.bar(df, x="Configuration", y="Success Rate", color="Architecture",
                    pattern_shape="Recovery", barmode="group",
                    title="Task Success Rate by Configuration")
        fig.update_layout(yaxis_tickformat=".0%")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        fig = px.bar(df, x="Configuration", y="Failure Detection", color="Architecture",
                    pattern_shape="Recovery", barmode="group",
                    title="Failure Detection Rate")
        fig.update_layout(yaxis_tickformat=".0%")
        st.plotly_chart(fig, use_container_width=True)

    # 2. Recovery Analysis
    col3, col4 = st.columns(2)
    with col3:
        fig = px.bar(df, x="Configuration", y="Recovery Success", color="Architecture",
                    pattern_shape="Recovery", barmode="group",
                    title="Recovery Success Rate")
        fig.update_layout(yaxis_tickformat=".0%")
        st.plotly_chart(fig, use_container_width=True)

    with col4:
        fig = px.bar(df, x="Configuration", y="Avg Latency (ms)", color="Architecture",
                    pattern_shape="Recovery", barmode="group",
                    title="Average Task Latency (ms)")
        st.plotly_chart(fig, use_container_width=True)

    # 3. Latency Distribution (Box plot simulation)
    st.subheader("⏱️ Latency Analysis")
    col5, col6 = st.columns(2)
    with col5:
        fig = px.scatter(df, x="Avg Latency (ms)", y="Std Latency (ms)",
                        color="Architecture", symbol="Recovery",
                        size="Total Runs", hover_data=["Configuration"],
                        title="Latency Mean vs Std Deviation")
        st.plotly_chart(fig, use_container_width=True)

    with col6:
        # Radar chart for multi-dimensional comparison
        categories = ["Success Rate", "Failure Detection", "Recovery Success",
                     "Verification Success", "Graceful Failure"]

        fig = go.Figure()
        for _, row in df.iterrows():
            values = [row[c] for c in categories]
            fig.add_trace(go.Scatterpolar(
                r=values,
                theta=categories,
                fill='toself',
                name=row["Configuration"]
            ))
        fig.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 1])),
            showlegend=True,
            title="Multi-dimensional Configuration Comparison"
        )
        st.plotly_chart(fig, use_container_width=True)

    # 4. Recovery Quality Metrics
    st.subheader("🔧 Recovery Quality Metrics")
    col7, col8 = st.columns(2)
    with col7:
        fig = px.bar(df, x="Configuration", y="False Recovery", color="Architecture",
                    pattern_shape="Recovery", barmode="group",
                    title="False Recovery Rate (Lower is Better)")
        fig.update_layout(yaxis_tickformat=".1%")
        st.plotly_chart(fig, use_container_width=True)

    with col8:
        fig = px.bar(df, x="Configuration", y="Unnecessary Retry", color="Architecture",
                    pattern_shape="Recovery", barmode="group",
                    title="Unnecessary Retry Rate (Lower is Better)")
        fig.update_layout(yaxis_tickformat=".1%")
        st.plotly_chart(fig, use_container_width=True)

    # 5. Statistical Significance
    st.subheader("📊 Statistical Analysis")
    for config_name in selected_configs:
        metrics = filtered_data[config_name]
        if metrics.get("confidence_interval"):
            ci = metrics["confidence_interval"]
            with st.expander(f"Confidence Interval: {config_name}"):
                st.metric("Mean Success Rate", f"{ci['mean']*100:.1f}%")
                st.metric("95% CI", f"[{ci['lower']*100:.1f}%, {ci['upper']*100:.1f}%]")

    # Architecture-level summary
    st.subheader("🏗️ Architecture-Level Summary")
    arch_summary = df.groupby("Architecture").agg({
        "Success Rate": "mean",
        "Failure Detection": "mean",
        "Recovery Success": "mean",
        "Avg Latency (ms)": "mean",
        "Avg Tool Calls": "mean",
        "False Recovery": "mean",
        "Total Runs": "sum"
    }).reset_index()

    st.dataframe(arch_summary.style.format({
        "Success Rate": "{:.1%}",
        "Failure Detection": "{:.1%}",
        "Recovery Success": "{:.1%}",
        "False Recovery": "{:.1%}"
    }), use_container_width=True)

    # Recovery mode summary
    recovery_summary = df.groupby("Recovery").agg({
        "Success Rate": "mean",
        "Recovery Success": "mean",
        "Avg Latency (ms)": "mean",
        "False Recovery": "mean",
        "Total Runs": "sum"
    }).reset_index()

    st.dataframe(recovery_summary.style.format({
        "Success Rate": "{:.1%}",
        "Recovery Success": "{:.1%}",
        "False Recovery": "{:.1%}"
    }), use_container_width=True)


if __name__ == "__main__":
    render_agent_comparison()