"""Research Results page for AgentFailure Lab Dashboard."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import numpy as np
from typing import Dict, Any, List
from scipy import stats

from app.storage.database import experiment_repo
from app.evaluation.metrics import ExperimentEvaluator
from app.models import ExperimentId


def render_research_results():
    """Render the research results page."""
    st.title("📚 Research Results")
    st.markdown("""
    Statistical analysis and research-ready results for the AgentFailure Lab experiments.
    This page provides publication-ready tables, statistical significance tests, and key findings.
    """)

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
        st.warning("No comparison data available. Run the experiment first.")
        return

    # Key Research Questions
    st.subheader("🔬 Research Questions")

    st.markdown("""
    **Primary Research Question:**
    > *"Can a lightweight, standardized fault-injection and recovery-analysis framework improve the reliability
    of autonomous AI agents while maintaining an acceptable computational overhead?"*

    **Specific Hypotheses:**
    1. **H1:** Multi-agent architectures show higher task success rates than single-agent architectures under faults
    2. **H2:** Recovery mechanisms significantly improve task success rates compared to no recovery
    3. **H3:** Multi-agent with recovery has the best overall reliability
    4. **H4:** Computational overhead of recovery is acceptable (< 50% latency increase)
    """)

    # Statistical comparison table
    st.subheader("📊 Statistical Comparison Table")

    configs = list(comparison_data.keys())
    metrics_names = [
        "task_success_rate", "failure_detection_rate", "recovery_success_rate",
        "mean_task_latency_ms", "std_task_latency_ms", "mean_recovery_latency_ms",
        "mean_tool_calls", "mean_model_calls", "mean_retry_count",
        "false_recovery_rate", "unnecessary_retry_rate", "verification_success_rate",
        "graceful_failure_rate", "mean_failure_propagation"
    ]

    # Build comparison DataFrame
    rows = []
    for config_name in configs:
        metrics = comparison_data[config_name]
        row = {"Configuration": config_name}
        for m in metrics_names:
            val = metrics.get(m, 0)
            if "rate" in m:
                row[m.replace("_", " ").title()] = f"{val*100:.1f}%"
            elif "latency" in m:
                row[m.replace("_", " ").title()] = f"{val:.1f} ms"
            else:
                row[m.replace("_", " ").title()] = f"{val:.2f}"
        rows.append(row)

    df_comparison = pd.DataFrame(rows)
    st.dataframe(df_comparison, use_container_width=True)

    # Statistical significance tests
    st.subheader("📈 Statistical Significance Tests")

    # Get raw run data for t-tests
    from app.storage.database import run_repo, metrics_repo
    runs = run_repo.list_by_experiment(selected_exp_id)

    run_metrics = {}
    for run in runs:
        m = metrics_repo.get_run_metrics(run.id)
        if m:
            key = (run.architecture, run.recovery_mode, run.fault_category or "none")
            if key not in run_metrics:
                run_metrics[key] = []
            run_metrics[key].append(m.task_success)

    # Pairwise comparisons
    st.markdown("**Pairwise t-tests (Task Success Rate)**")

    comparisons = [
        (("single_agent", "none", "none"), ("single_agent", "basic", "none"), "Single: No Recovery vs With Recovery"),
        (("multi_agent", "none", "none"), ("multi_agent", "basic", "none"), "Multi: No Recovery vs With Recovery"),
        (("single_agent", "none", "none"), ("multi_agent", "none", "none"), "No Recovery: Single vs Multi"),
        (("single_agent", "basic", "none"), ("multi_agent", "basic", "none"), "With Recovery: Single vs Multi"),
        (("single_agent", "none", "none"), ("multi_agent", "basic", "none"), "Best vs Worst Case"),
    ]

    sig_results = []
    for key1, key2, label in comparisons:
        data1 = run_metrics.get(key1, [])
        data2 = run_metrics.get(key2, [])

        if len(data1) > 1 and len(data2) > 1:
            # Convert boolean to float
            vals1 = [float(v) for v in data1]
            vals2 = [float(v) for v in data2]

            t_stat, p_val = stats.ttest_ind(vals1, vals2)
            mean1, mean2 = np.mean(vals1), np.mean(vals2)

            sig_results.append({
                "Comparison": label,
                f"Mean ({key1[0]})": f"{mean1*100:.1f}%",
                f"Mean ({key2[0]})": f"{mean2*100:.1f}%",
                "Difference": f"{(mean2-mean1)*100:.1f}%",
                "t-statistic": f"{t_stat:.3f}",
                "p-value": f"{p_val:.4f}",
                "Significant (p<0.05)": "✅ Yes" if p_val < 0.05 else "❌ No"
            })
        else:
            sig_results.append({
                "Comparison": label,
                "Error": "Insufficient data for t-test"
            })

    if sig_results:
        df_sig = pd.DataFrame(sig_results)
        st.dataframe(df_sig, use_container_width=True)

    # Effect sizes
    st.subheader("📏 Effect Sizes (Cohen's d)")

    effect_results = []
    for key1, key2, label in comparisons:
        data1 = run_metrics.get(key1, [])
        data2 = run_metrics.get(key2, [])

        if len(data1) > 1 and len(data2) > 1:
            vals1 = [float(v) for v in data1]
            vals2 = [float(v) for v in data2]

            mean1, mean2 = np.mean(vals1), np.mean(vals2)
            std1, std2 = np.std(vals1, ddof=1), np.std(vals2, ddof=1)

            # Pooled standard deviation
            n1, n2 = len(vals1), len(vals2)
            pooled_std = np.sqrt(((n1-1)*std1**2 + (n2-1)*std2**2) / (n1 + n2 - 2))

            if pooled_std > 0:
                d = (mean2 - mean1) / pooled_std
                effect_results.append({
                    "Comparison": label,
                    "Cohen's d": f"{d:.3f}",
                    "Effect Size": "Large" if abs(d) > 0.8 else ("Medium" if abs(d) > 0.5 else ("Small" if abs(d) > 0.2 else "Negligible"))
                })

    if effect_results:
        df_effect = pd.DataFrame(effect_results)
        st.dataframe(df_effect, use_container_width=True)

    # Confidence intervals
    st.subheader("📊 95% Confidence Intervals")

    ci_rows = []
    for config_name in configs:
        metrics = comparison_data[config_name]
        if metrics.get("confidence_interval"):
            ci = metrics["confidence_interval"]
            ci_rows.append({
                "Configuration": config_name,
                "Mean Success Rate": f"{ci['mean']*100:.1f}%",
                "95% CI Lower": f"{ci['lower']*100:.1f}%",
                "95% CI Upper": f"{ci['upper']*100:.1f}%",
                "CI Width": f"{(ci['upper']-ci['lower'])*100:.1f}%"
            })

    if ci_rows:
        df_ci = pd.DataFrame(ci_rows)
        st.dataframe(df_ci, use_container_width=True)

        # CI visualization
        fig = go.Figure()
        for _, row in df_ci.iterrows():
            fig.add_trace(go.Scatter(
                x=[row["Configuration"], row["Configuration"]],
                y=[float(row["95% CI Lower"].rstrip('%')), float(row["95% CI Upper"].rstrip('%'))],
                mode='lines+markers',
                name=row["Configuration"],
                line=dict(width=3),
                marker=dict(size=10),
                showlegend=True
            ))
            # Mean point
            fig.add_trace(go.Scatter(
                x=[row["Configuration"]],
                y=[float(row["Mean Success Rate"].rstrip('%'))],
                mode='markers',
                marker=dict(size=12, symbol='diamond'),
                showlegend=False
            ))
        fig.update_layout(
            title="95% Confidence Intervals for Task Success Rate",
            yaxis_title="Success Rate (%)",
            xaxis_title="Configuration"
        )
        st.plotly_chart(fig, use_container_width=True)

    # Key Findings Summary
    st.subheader("🎯 Key Findings")

    # Calculate key metrics
    single_no_rec = comparison_data.get("Single Agent, No Recovery", {})
    single_with_rec = comparison_data.get("Single Agent, With Recovery", {})
    multi_no_rec = comparison_data.get("Multi Agent, No Recovery", {})
    multi_with_rec = comparison_data.get("Multi Agent, With Recovery", {})

    findings = []

    # H1: Multi-agent vs Single-agent under faults
    if multi_no_rec and single_no_rec:
        diff = multi_no_rec.get("task_success_rate", 0) - single_no_rec.get("task_success_rate", 0)
        if diff > 0.05:
            findings.append(f"✅ **H1 Supported:** Multi-agent shows {diff*100:.1f}% higher success rate than single-agent without recovery")
        elif diff < -0.05:
            findings.append(f"❌ **H1 Not Supported:** Single-agent outperforms multi-agent by {abs(diff)*100:.1f}%")
        else:
            findings.append(f"⚖️ **H1 Inconclusive:** Difference is {diff*100:.1f}% (within noise)")

    # H2: Recovery improves success
    if single_with_rec and single_no_rec:
        diff = single_with_rec.get("task_success_rate", 0) - single_no_rec.get("task_success_rate", 0)
        if diff > 0.05:
            findings.append(f"✅ **H2 Supported:** Recovery improves single-agent success by {diff*100:.1f}%")
        elif diff < -0.05:
            findings.append(f"❌ **H2 Not Supported:** Recovery decreases single-agent success by {abs(diff)*100:.1f}%")
        else:
            findings.append(f"⚖️ **H2 Inconclusive:** Recovery effect on single-agent is {diff*100:.1f}%")

    if multi_with_rec and multi_no_rec:
        diff = multi_with_rec.get("task_success_rate", 0) - multi_no_rec.get("task_success_rate", 0)
        if diff > 0.05:
            findings.append(f"✅ **H2 Supported:** Recovery improves multi-agent success by {diff*100:.1f}%")
        elif diff < -0.05:
            findings.append(f"❌ **H2 Not Supported:** Recovery decreases multi-agent success by {abs(diff)*100:.1f}%")
        else:
            findings.append(f"⚖️ **H2 Inconclusive:** Recovery effect on multi-agent is {diff*100:.1f}%")

    # H3: Best configuration
    best_config = max(comparison_data.items(), key=lambda x: x[1].get("task_success_rate", 0))
    worst_config = min(comparison_data.items(), key=lambda x: x[1].get("task_success_rate", 0))
    findings.append(f"🏆 **Best Configuration:** {best_config[0]} ({best_config[1].get('task_success_rate', 0)*100:.1f}% success)")
    findings.append(f"📉 **Worst Configuration:** {worst_config[0]} ({worst_config[1].get('task_success_rate', 0)*100:.1f}% success)")

    # H4: Overhead
    if single_with_rec and single_no_rec:
        base_lat = single_no_rec.get("mean_task_latency_ms", 0)
        rec_lat = single_with_rec.get("mean_task_latency_ms", 0)
        if base_lat > 0:
            overhead = (rec_lat - base_lat) / base_lat * 100
            if overhead < 50:
                findings.append(f"✅ **H4 Supported:** Single-agent recovery overhead is {overhead:.1f}% (< 50%)")
            else:
                findings.append(f"⚠️ **H4 Caution:** Single-agent recovery overhead is {overhead:.1f}% (> 50%)")

    if multi_with_rec and multi_no_rec:
        base_lat = multi_no_rec.get("mean_task_latency_ms", 0)
        rec_lat = multi_with_rec.get("mean_task_latency_ms", 0)
        if base_lat > 0:
            overhead = (rec_lat - base_lat) / base_lat * 100
            if overhead < 50:
                findings.append(f"✅ **H4 Supported:** Multi-agent recovery overhead is {overhead:.1f}% (< 50%)")
            else:
                findings.append(f"⚠️ **H4 Caution:** Multi-agent recovery overhead is {overhead:.1f}% (> 50%)")

    for finding in findings:
        st.markdown(finding)

    # Limitations
    st.subheader("⚠️ Limitations & Caveats")
    st.markdown("""
    1. **Mock Mode:** Experiments run in mock mode with simulated tools - no real LLM calls
    2. **Deterministic Faults:** Fault injection uses fixed seeds for reproducibility
    3. **Limited Repetitions:** Statistical power limited by number of repetitions
    4. **Simulated Tasks:** Tasks use predefined simulated tools, not real APIs
    5. **Single Fault at a Time:** Compound fault interactions not fully explored
    6. **Recovery Strategies:** Limited to predefined strategies; real agents may use more sophisticated approaches
    """)

    # Export research report
    st.divider()
    st.subheader("📄 Export Research Report")

    report = f"""# AgentFailure Lab - Experiment Report

## Experiment: {selected_exp_name}

## Configurations Tested
"""

    for config_name in configs:
        metrics = comparison_data[config_name]
        report += f"""
### {config_name}
- Task Success Rate: {metrics.get('task_success_rate', 0)*100:.1f}%
- Failure Detection Rate: {metrics.get('failure_detection_rate', 0)*100:.1f}%
- Recovery Success Rate: {metrics.get('recovery_success_rate', 0)*100:.1f}%
- Mean Task Latency: {metrics.get('mean_task_latency_ms', 0):.1f} ms
- Mean Recovery Latency: {metrics.get('mean_recovery_latency_ms', 0):.1f} ms
- Mean Tool Calls: {metrics.get('mean_tool_calls', 0):.1f}
- False Recovery Rate: {metrics.get('false_recovery_rate', 0)*100:.1f}%
"""

    report += f"""
## Statistical Tests
"""

    if sig_results:
        for r in sig_results:
            report += f"- {r.get('Comparison', '')}: p={r.get('p-value', 'N/A')} ({r.get('Significant (p<0.05)', '')})\n"

    report += f"""
## Key Findings
"""
    for f in findings:
        report += f"- {f}\n"

    report += f"""
## Limitations
1. Mock mode with simulated tools
2. Deterministic fault injection
3. Limited repetitions
4. Predefined tasks and recovery strategies
"""

    st.download_button(
        "Download Research Report (Markdown)",
        report,
        f"research_report_{selected_exp_id[:8]}.md",
        "text/markdown"
    )


if __name__ == "__main__":
    render_research_results()