"""Reliability Metrics page for AgentFailure Lab Dashboard."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import numpy as np
from typing import Dict, Any, List

from app.storage.database import experiment_repo, run_repo, metrics_repo
from app.evaluation.metrics import ExperimentEvaluator
from app.models import ExperimentId


def render_reliability_metrics():
    """Render the reliability metrics page."""
    st.title("📊 Reliability Metrics")
    st.markdown("Deep dive into reliability metrics: success rates, consistency, failure propagation, and more.")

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
            all_metrics.append({
                "Run ID": run.id[:8],
                "Task": run.task_id[:8],
                "Architecture": run.architecture,
                "Recovery": run.recovery_mode,
                "Fault": run.fault_category or "none",
                "Task Success": metrics.task_success,
                "Failure Detected": metrics.failure_detected,
                "Failure Detected Count": metrics.failure_detected_count,
                "Injected Failures": metrics.injected_failure_count,
                "Recovery Attempted": metrics.recovery_attempted,
                "Recovery Successful": metrics.recovery_successful,
                "Recovery Latency (ms)": metrics.recovery_latency_ms,
                "Task Latency (ms)": metrics.task_latency_ms,
                "Tool Calls": metrics.tool_calls,
                "Model Calls": metrics.model_calls,
                "Retry Count": metrics.retry_count,
                "False Recovery": metrics.false_recovery_count,
                "Unnecessary Retry": metrics.unnecessary_retry_count,
                "Verification Success": metrics.verification_success,
                "Graceful Failure": metrics.graceful_failure,
                "Failure Propagation": metrics.failure_propagation_count
            })

    if not all_metrics:
        st.warning("No detailed metrics available.")
        return

    df = pd.DataFrame(all_metrics)

    # Overall reliability summary
    st.subheader("🎯 Overall Reliability Summary")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        overall_success = df["Task Success"].mean()
        st.metric("Overall Success Rate", f"{overall_success*100:.1f}%")
    with col2:
        overall_failure_detect = df["Failure Detected"].mean()
        st.metric("Failure Detection Rate", f"{overall_failure_detect*100:.1f}%")
    with col3:
        recovery_runs = df[df["Injected Failures"] > 0]
        if len(recovery_runs) > 0:
            overall_recovery = recovery_runs["Recovery Successful"].mean()
            st.metric("Overall Recovery Rate", f"{overall_recovery*100:.1f}%")
        else:
            st.metric("Overall Recovery Rate", "N/A")
    with col4:
        avg_latency = df["Task Latency (ms)"].mean()
        st.metric("Avg Task Latency", f"{avg_latency:.1f} ms")

    # Consistency analysis (across repetitions)
    st.subheader("🔁 Consistency Analysis (Repeated Runs)")

    # Group by configuration and task
    config_cols = ["Architecture", "Recovery", "Fault", "Task"]
    consistency_data = []

    for config, group in df.groupby(config_cols):
        if len(group) > 1:  # Only analyze if multiple repetitions
            success_rate = group["Task Success"].mean()
            success_std = group["Task Success"].std()
            latency_mean = group["Task Latency (ms)"].mean()
            latency_std = group["Task Latency (ms)"].std()
            latency_cv = latency_std / latency_mean if latency_mean > 0 else 0

            consistency_data.append({
                "Architecture": config[0],
                "Recovery": config[1],
                "Fault": config[2],
                "Task": config[3],
                "Repetitions": len(group),
                "Success Rate": success_rate,
                "Success Std": success_std,
                "Latency Mean (ms)": latency_mean,
                "Latency Std (ms)": latency_std,
                "Latency CV": latency_cv
            })

    if consistency_data:
        df_consistency = pd.DataFrame(consistency_data)

        col1, col2 = st.columns(2)
        with col1:
            fig = px.bar(df_consistency, x="Task", y="Success Rate", color="Architecture",
                        pattern_shape="Recovery", facet_col="Fault", barmode="group",
                        title="Success Rate Consistency Across Repetitions")
            fig.update_layout(yaxis_tickformat=".0%")
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            fig = px.bar(df_consistency, x="Task", y="Latency CV", color="Architecture",
                        pattern_shape="Recovery", facet_col="Fault", barmode="group",
                        title="Latency Coefficient of Variation (Lower = More Consistent)")
            st.plotly_chart(fig, use_container_width=True)

        # Consistency table
        st.dataframe(df_consistency.style.format({
            "Success Rate": "{:.1%}",
            "Success Std": "{:.3f}",
            "Latency Mean (ms)": "{:.1f}",
            "Latency Std (ms)": "{:.1f}",
            "Latency CV": "{:.3f}"
        }), use_container_width=True)

    # Failure propagation analysis
    st.subheader("🌊 Failure Propagation Analysis")

    propagation_data = df[df["Injected Failures"] > 0].copy()
    if len(propagation_data) > 0:
        col1, col2 = st.columns(2)
        with col1:
            fig = px.box(propagation_data, x="Architecture", y="Failure Propagation",
                        color="Recovery", facet_col="Fault",
                        title="Failure Propagation by Architecture & Recovery")
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            fig = px.scatter(propagation_data, x="Injected Failures", y="Failure Propagation",
                            color="Architecture", symbol="Recovery", facet_col="Fault",
                            title="Injected Failures vs Propagation")
            st.plotly_chart(fig, use_container_width=True)

        # Propagation by configuration
        prop_summary = propagation_data.groupby(["Architecture", "Recovery", "Fault"]).agg(
            Mean_Propagation=("Failure Propagation", "mean"),
            Max_Propagation=("Failure Propagation", "max"),
            Count=("Failure Propagation", "count")
        ).reset_index()

        st.dataframe(prop_summary, use_container_width=True)
    else:
        st.info("No failure propagation data (run with faults injected)")

    # Recovery effectiveness
    st.subheader("🔧 Recovery Effectiveness")

    recovery_data = df[df["Recovery Attempted"] == True].copy()
    if len(recovery_data) > 0:
        col1, col2 = st.columns(2)
        with col1:
            fig = px.histogram(recovery_data, x="Recovery Latency (ms)", color="Architecture",
                              pattern_shape="Recovery", facet_col="Fault", nbins=20,
                              title="Recovery Latency Distribution")
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            # Recovery success by retry count
            retry_recovery = recovery_data.groupby(["Retry Count", "Architecture", "Recovery"]).agg(
                Recovery_Success=("Recovery Successful", "mean"),
                Count=("Recovery Successful", "count")
            ).reset_index()

            fig = px.line(retry_recovery, x="Retry Count", y="Recovery_Success", color="Architecture",
                         pattern_shape="Recovery", markers=True,
                         title="Recovery Success Rate by Retry Count")
            fig.update_layout(yaxis_tickformat=".0%")
            st.plotly_chart(fig, use_container_width=True)

        # False recovery analysis
        st.subheader("❌ False Recovery & Unnecessary Retry Analysis")
        col3, col4 = st.columns(2)
        with col3:
            false_recovery = df.groupby(["Architecture", "Recovery", "Fault"]).agg(
                False_Recovery_Rate=("False Recovery", "mean"),
                Count=("False Recovery", "count")
            ).reset_index()
            fig = px.bar(false_recovery, x="Fault", y="False_Recovery_Rate",
                        color="Architecture", pattern_shape="Recovery", barmode="group",
                        title="False Recovery Rate by Configuration")
            fig.update_layout(yaxis_tickformat=".1%")
            st.plotly_chart(fig, use_container_width=True)

        with col4:
            unnec_retry = df.groupby(["Architecture", "Recovery", "Fault"]).agg(
                Unnecessary_Retry_Rate=("Unnecessary Retry", "mean"),
                Count=("Unnecessary Retry", "count")
            ).reset_index()
            fig = px.bar(unnec_retry, x="Fault", y="Unnecessary_Retry_Rate",
                        color="Architecture", pattern_shape="Recovery", barmode="group",
                        title="Unnecessary Retry Rate by Configuration")
            fig.update_layout(yaxis_tickformat=".1%")
            st.plotly_chart(fig, use_container_width=True)

    # Verification and graceful failure
    st.subheader("✅ Verification & Graceful Failure")
    col1, col2 = st.columns(2)
    with col1:
        verif_data = df.groupby(["Architecture", "Recovery", "Fault"]).agg(
            Verification_Rate=("Verification Success", "mean"),
            Count=("Verification Success", "count")
        ).reset_index()
        fig = px.bar(verif_data, x="Fault", y="Verification_Rate",
                    color="Architecture", pattern_shape="Recovery", barmode="group",
                    title="Verification Success Rate")
        fig.update_layout(yaxis_tickformat=".0%")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        graceful_data = df.groupby(["Architecture", "Recovery", "Fault"]).agg(
            Graceful_Failure_Rate=("Graceful Failure", "mean"),
            Count=("Graceful Failure", "count")
        ).reset_index()
        fig = px.bar(graceful_data, x="Fault", y="Graceful_Failure_Rate",
                    color="Architecture", pattern_shape="Recovery", barmode="group",
                    title="Graceful Failure Rate")
        fig.update_layout(yaxis_tickformat=".0%")
        st.plotly_chart(fig, use_container_width=True)

    # Pass-k analysis (if multiple repetitions)
    st.subheader("🎯 Pass-k Analysis")
    st.markdown("Probability of at least one successful run out of k repetitions.")

    pass_k_data = []
    for config, group in df.groupby(config_cols):
        if len(group) >= 2:
            success_count = group["Task Success"].sum()
            total = len(group)
            for k in range(1, total + 1):
                # Probability of at least 1 success in k runs
                # Using binomial: 1 - (1-p)^k where p = success_rate
                p = success_count / total
                pass_k = 1 - (1 - p) ** k
                pass_k_data.append({
                    "Architecture": config[0],
                    "Recovery": config[1],
                    "Fault": config[2],
                    "Task": config[3],
                    "k": k,
                    "Pass@k": pass_k
                })

    if pass_k_data:
        df_pass_k = pd.DataFrame(pass_k_data)
        fig = px.line(df_pass_k, x="k", y="Pass@k", color="Architecture",
                     pattern_shape="Recovery", facet_col="Fault", markers=True,
                     title="Pass@k: Probability of ≥1 Success in k Repetitions")
        fig.update_layout(yaxis_tickformat=".0%")
        st.plotly_chart(fig, use_container_width=True)

    # Export section
    st.divider()
    st.subheader("📥 Export Data")
    col1, col2, col3 = st.columns(3)
    with col1:
        csv = df.to_csv(index=False)
        st.download_button("Download Run Metrics (CSV)", csv, "run_metrics.csv", "text/csv")
    with col2:
        if consistency_data:
            csv = df_consistency.to_csv(index=False)
            st.download_button("Download Consistency (CSV)", csv, "consistency.csv", "text/csv")
    with col3:
        # Comparison data export
        comp_rows = []
        for config_name, metrics in comparison_data.items():
            comp_rows.append({
                "Configuration": config_name,
                **metrics
            })
        if comp_rows:
            csv = pd.DataFrame(comp_rows).to_csv(index=False)
            st.download_button("Download Comparison (CSV)", csv, "comparison.csv", "text/csv")


if __name__ == "__main__":
    render_reliability_metrics()