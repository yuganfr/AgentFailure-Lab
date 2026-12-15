"""Cost and Latency Analysis page for AgentFailure Lab Dashboard."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from typing import Dict, Any, List

from app.storage.database import experiment_repo, run_repo, metrics_repo
from app.evaluation.metrics import ExperimentEvaluator
from app.models import ExperimentId


def render_cost_latency_analysis():
    """Render the cost and latency analysis page."""
    st.title("💰 Cost & Latency Analysis")
    st.markdown("Analyze computational overhead, token consumption, and latency characteristics.")

    # Get experiments
    experiments = experiment_repo.list(limit=50)

    if not experiments:
        st.info("No experiments found.")
        return

    # Experiment selector
    exp_options = {f"{exp.name} ({exp.id[:8]})": exp.id for exp in experiments}
    selected_exp_name = st.selectbox("Select Experiment", list(exp_options.keys()))
    selected_exp_id = exp_options[selected_exp_name]

    evaluator = ExperimentEvaluator()
    comparison_data = evaluator.get_comparison_data(ExperimentId(value=selected_exp_id))

    if not comparison_data:
        st.warning("No metrics data available. Run the experiment first.")
        return

    # Get all runs for detailed analysis
    runs = run_repo.list_by_experiment(selected_exp_id)

    # Collect all run metrics
    all_metrics = []
    for run in runs:
        metrics = metrics_repo.get_run_metrics(run.id)
        if metrics:
            token_usage = metrics.token_usage_json or {}
            all_metrics.append({
                "Run ID": run.id[:8],
                "Task": run.task_id[:8],
                "Architecture": run.architecture,
                "Recovery": run.recovery_mode,
                "Fault": run.fault_category or "none",
                "Task Latency (ms)": metrics.task_latency_ms,
                "Recovery Latency (ms)": metrics.recovery_latency_ms,
                "Tool Calls": metrics.tool_calls,
                "Model Calls": metrics.model_calls,
                "Retry Count": metrics.retry_count,
                "Prompt Tokens": token_usage.get("prompt", 0),
                "Completion Tokens": token_usage.get("completion", 0),
                "Total Tokens": token_usage.get("total", 0),
                "Task Success": metrics.task_success
            })

    if not all_metrics:
        st.warning("No detailed metrics available.")
        return

    df = pd.DataFrame(all_metrics)

    # Summary metrics
    st.subheader("📊 Cost & Latency Overview")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        avg_latency = df["Task Latency (ms)"].mean()
        st.metric("Avg Task Latency", f"{avg_latency:.1f} ms")
    with col2:
        avg_recovery_latency = df[df["Recovery Latency (ms)"] > 0]["Recovery Latency (ms)"].mean()
        st.metric("Avg Recovery Latency", f"{avg_recovery_latency:.1f} ms" if not pd.isna(avg_recovery_latency) else "N/A")
    with col3:
        total_tokens = df["Total Tokens"].sum()
        st.metric("Total Tokens", f"{total_tokens:,}")
    with col4:
        avg_tool_calls = df["Tool Calls"].mean()
        st.metric("Avg Tool Calls", f"{avg_tool_calls:.1f}")

    # Latency by configuration
    st.subheader("⏱️ Latency by Configuration")

    latency_config = df.groupby(["Architecture", "Recovery", "Fault"]).agg(
        Mean_Task_Latency=("Task Latency (ms)", "mean"),
        Std_Task_Latency=("Task Latency (ms)", "std"),
        Mean_Recovery_Latency=("Recovery Latency (ms)", "mean"),
        Mean_Tool_Calls=("Tool Calls", "mean"),
        Mean_Model_Calls=("Model Calls", "mean"),
        Count=("Task Latency (ms)", "count")
    ).reset_index()

    col1, col2 = st.columns(2)
    with col1:
        fig = px.bar(latency_config, x="Fault", y="Mean_Task_Latency",
                    color="Architecture", pattern_shape="Recovery", barmode="group",
                    error_y="Std_Task_Latency",
                    title="Mean Task Latency by Configuration")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        fig = px.bar(latency_config, x="Fault", y="Mean_Recovery_Latency",
                    color="Architecture", pattern_shape="Recovery", barmode="group",
                    title="Mean Recovery Latency by Configuration")
        st.plotly_chart(fig, use_container_width=True)

    # Latency distribution
    st.subheader("📈 Latency Distributions")

    col1, col2 = st.columns(2)
    with col1:
        fig = px.box(df, x="Architecture", y="Task Latency (ms)", color="Recovery",
                    facet_col="Fault", points="all",
                    title="Task Latency Distribution")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        recovery_latency_data = df[df["Recovery Latency (ms)"] > 0]
        if len(recovery_latency_data) > 0:
            fig = px.box(recovery_latency_data, x="Architecture", y="Recovery Latency (ms)", color="Recovery",
                        facet_col="Fault", points="all",
                        title="Recovery Latency Distribution")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No recovery latency data")

    # Token usage analysis
    st.subheader("🪙 Token Usage Analysis")

    token_config = df.groupby(["Architecture", "Recovery", "Fault"]).agg(
        Mean_Total_Tokens=("Total Tokens", "mean"),
        Mean_Prompt_Tokens=("Prompt Tokens", "mean"),
        Mean_Completion_Tokens=("Completion Tokens", "mean"),
        Total_Tokens=("Total Tokens", "sum"),
        Count=("Total Tokens", "count")
    ).reset_index()

    col1, col2 = st.columns(2)
    with col1:
        fig = px.bar(token_config, x="Fault", y="Mean_Total_Tokens",
                    color="Architecture", pattern_shape="Recovery", barmode="group",
                    title="Mean Total Tokens by Configuration")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        # Token breakdown
        token_breakdown = token_config.melt(
            id_vars=["Architecture", "Recovery", "Fault"],
            value_vars=["Mean_Prompt_Tokens", "Mean_Completion_Tokens"],
            var_name="Token Type", value_name="Mean Tokens"
        )
        fig = px.bar(token_breakdown, x="Fault", y="Mean Tokens", color="Token Type",
                    pattern_shape="Architecture", facet_col="Recovery", barmode="stack",
                    title="Token Breakdown: Prompt vs Completion")
        st.plotly_chart(fig, use_container_width=True)

    # Tool calls analysis
    st.subheader("🔧 Tool Calls Analysis")

    col1, col2 = st.columns(2)
    with col1:
        fig = px.box(df, x="Architecture", y="Tool Calls", color="Recovery",
                    facet_col="Fault", points="all",
                    title="Tool Calls Distribution")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        fig = px.box(df, x="Architecture", y="Model Calls", color="Recovery",
                    facet_col="Fault", points="all",
                    title="Model Calls Distribution")
        st.plotly_chart(fig, use_container_width=True)

    # Retry analysis
    st.subheader("🔄 Retry Analysis")

    retry_config = df.groupby(["Architecture", "Recovery", "Fault"]).agg(
        Mean_Retries=("Retry Count", "mean"),
        Max_Retries=("Retry Count", "max"),
        Total_Retries=("Retry Count", "sum"),
        Count=("Retry Count", "count")
    ).reset_index()

    col1, col2 = st.columns(2)
    with col1:
        fig = px.bar(retry_config, x="Fault", y="Mean_Retries",
                    color="Architecture", pattern_shape="Recovery", barmode="group",
                    title="Mean Retries by Configuration")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        # Retry vs latency correlation
        fig = px.scatter(df, x="Retry Count", y="Task Latency (ms)", color="Architecture",
                        symbol="Recovery", facet_col="Fault",
                        title="Retry Count vs Task Latency",
                        trendline="ols")
        st.plotly_chart(fig, use_container_width=True)

    # Computational overhead
    st.subheader("💻 Computational Overhead")

    # Compare with and without recovery
    overhead_data = []
    for (arch, fault), group in df.groupby(["Architecture", "Fault"]):
        no_recovery = group[group["Recovery"] == "none"]
        with_recovery = group[group["Recovery"] != "none"]

        if len(no_recovery) > 0 and len(with_recovery) > 0:
            base_latency = no_recovery["Task Latency (ms)"].mean()
            recovery_latency = with_recovery["Task Latency (ms)"].mean()
            overhead_pct = ((recovery_latency - base_latency) / base_latency * 100) if base_latency > 0 else 0

            base_tokens = no_recovery["Total Tokens"].mean()
            recovery_tokens = with_recovery["Total Tokens"].mean()
            token_overhead_pct = ((recovery_tokens - base_tokens) / base_tokens * 100) if base_tokens > 0 else 0

            base_tools = no_recovery["Tool Calls"].mean()
            recovery_tools = with_recovery["Tool Calls"].mean()
            tool_overhead_pct = ((recovery_tools - base_tools) / base_tools * 100) if base_tools > 0 else 0

            overhead_data.append({
                "Architecture": arch,
                "Fault": fault,
                "Base Latency (ms)": base_latency,
                "Recovery Latency (ms)": recovery_latency,
                "Latency Overhead (%)": overhead_pct,
                "Base Tokens": base_tokens,
                "Recovery Tokens": recovery_tokens,
                "Token Overhead (%)": token_overhead_pct,
                "Base Tool Calls": base_tools,
                "Recovery Tool Calls": recovery_tools,
                "Tool Overhead (%)": tool_overhead_pct
            })

    if overhead_data:
        df_overhead = pd.DataFrame(overhead_data)

        col1, col2, col3 = st.columns(3)
        with col1:
            fig = px.bar(df_overhead, x="Fault", y="Latency Overhead (%)", color="Architecture", barmode="group",
                        title="Latency Overhead from Recovery")
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            fig = px.bar(df_overhead, x="Fault", y="Token Overhead (%)", color="Architecture", barmode="group",
                        title="Token Overhead from Recovery")
            st.plotly_chart(fig, use_container_width=True)

        with col3:
            fig = px.bar(df_overhead, x="Fault", y="Tool Overhead (%)", color="Architecture", barmode="group",
                        title="Tool Call Overhead from Recovery")
            st.plotly_chart(fig, use_container_width=True)

        st.dataframe(df_overhead.style.format({
            "Base Latency (ms)": "{:.1f}",
            "Recovery Latency (ms)": "{:.1f}",
            "Latency Overhead (%)": "{:.1f}%",
            "Base Tokens": "{:.1f}",
            "Recovery Tokens": "{:.1f}",
            "Token Overhead (%)": "{:.1f}%",
            "Base Tool Calls": "{:.1f}",
            "Recovery Tool Calls": "{:.1f}",
            "Tool Overhead (%)": "{:.1f}%"
        }), use_container_width=True)

    # Cost estimation (mock)
    st.subheader("💵 Estimated Cost Analysis")
    st.markdown("""
    *Note: Cost estimates are based on mock token counts. Real costs depend on the model provider pricing.*
    """)

    # Mock pricing (per 1M tokens)
    PRICING = {
        "nvidia/nemotron-3-ultra-550b-a55b": {"prompt": 5.00, "completion": 15.00}  # $ per 1M tokens
    }

    model = "nvidia/nemotron-3-ultra-550b-a55b"
    pricing = PRICING.get(model, {"prompt": 5.00, "completion": 15.00})

    cost_data = df.groupby(["Architecture", "Recovery", "Fault"]).agg(
        Total_Prompt_Tokens=("Prompt Tokens", "sum"),
        Total_Completion_Tokens=("Completion Tokens", "sum"),
        Count=("Prompt Tokens", "count")
    ).reset_index()

    cost_data["Prompt_Cost"] = cost_data["Total_Prompt_Tokens"] / 1_000_000 * pricing["prompt"]
    cost_data["Completion_Cost"] = cost_data["Total_Completion_Tokens"] / 1_000_000 * pricing["completion"]
    cost_data["Total_Cost"] = cost_data["Prompt_Cost"] + cost_data["Completion_Cost"]
    cost_data["Cost_Per_Run"] = cost_data["Total_Cost"] / cost_data["Count"]

    fig = px.bar(cost_data, x="Fault", y="Cost_Per_Run", color="Architecture",
                pattern_shape="Recovery", barmode="group",
                title=f"Estimated Cost Per Run ({model})")
    fig.update_layout(yaxis_title="Cost ($)")
    st.plotly_chart(fig, use_container_width=True)

    st.dataframe(cost_data.style.format({
        "Total_Prompt_Tokens": "{:,}",
        "Total_Completion_Tokens": "{:,}",
        "Prompt_Cost": "${:.6f}",
        "Completion_Cost": "${:.6f}",
        "Total_Cost": "${:.6f}",
        "Cost_Per_Run": "${:.6f}"
    }), use_container_width=True)

    # Export
    st.divider()
    st.subheader("📥 Export Data")
    col1, col2 = st.columns(2)
    with col1:
        csv = df.to_csv(index=False)
        st.download_button("Download All Metrics (CSV)", csv, "cost_latency_metrics.csv", "text/csv")
    with col2:
        csv = latency_config.to_csv(index=False)
        st.download_button("Download Latency Summary (CSV)", csv, "latency_summary.csv", "text/csv")


if __name__ == "__main__":
    render_cost_latency_analysis()