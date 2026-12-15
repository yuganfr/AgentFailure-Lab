"""Run Experiments page for AgentFailure Lab Dashboard."""

import streamlit as st
import time
import pandas as pd
from typing import Dict, Any, List

from app.storage.database import experiment_repo, run_repo
from app.experiments.manager import experiment_manager


def render_run_experiments():
    """Render the run experiments page."""
    st.title("▶️ Run Experiments")
    st.markdown("Execute experiments and monitor progress in real-time.")

    # Get experiments
    experiments = experiment_repo.list(limit=50)

    if not experiments:
        st.info("No experiments found. Create an experiment first on the 'Create Experiment' page.")
        return

    # Experiment selector
    exp_options = {f"{exp.name} ({exp.id[:8]}) - {exp.status}": exp.id for exp in experiments}
    selected_exp_name = st.selectbox("Select Experiment to Run", list(exp_options.keys()))
    selected_exp_id = exp_options[selected_exp_name]

    # Show experiment details
    exp_model = experiment_repo.get(selected_exp_id)
    if not exp_model:
        st.error("Experiment not found")
        return

    st.subheader(f"📋 {exp_model.name}")
    st.write(f"**Status:** {exp_model.status}")
    st.write(f"**Description:** {exp_model.description}")

    # Show config summary
    config = exp_model.config_json
    if config:
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Tasks", len(config.get("task_definitions", [])))
        with col2:
            st.metric("Single Agent Configs", len(config.get("agent_configs", [])))
        with col3:
            st.metric("Multi Agent Configs", len(config.get("multi_agent_configs", [])))
        with col4:
            st.metric("Fault Configs", len(config.get("fault_configs", [])))

        st.metric("Repetitions", config.get("repetitions", 1))
        st.metric("Random Seed", config.get("random_seed", 42))
        st.metric("Mock Mode", "Yes" if config.get("mock_mode", True) else "No")

    # Check if already completed
    if exp_model.status in ["completed", "running"]:
        st.warning(f"⚠️ Experiment is already {exp_model.status}.")
        if st.button("🔄 Re-run Experiment", type="secondary"):
            experiment_repo.update_status(selected_exp_id, "created")
            st.rerun()
        return

    # Run button
    st.divider()
    col1, col2 = st.columns([3, 1])
    with col1:
        run_button = st.button("🚀 Run Experiment", type="primary", use_container_width=True)
    with col2:
        if st.button("🧪 Dry Run (Estimate)"):
            total_runs = calculate_total_runs(config)
            st.info(f"Estimated runs: {total_runs}")
            estimated_time = total_runs * 2  # rough estimate
            st.info(f"Estimated time: ~{estimated_time} seconds")

    if run_button:
        run_experiment_with_progress(selected_exp_id)

    # Show recent runs
    st.divider()
    st.subheader("📜 Recent Runs")
    runs = run_repo.list_by_experiment(selected_exp_id)

    if runs:
        run_data = []
        for run in runs:
            run_data.append({
                "Run ID": run.id[:8],
                "Task": run.task_id[:8],
                "Architecture": run.architecture,
                "Recovery": run.recovery_mode,
                "Fault": run.fault_category or "none",
                "Status": run.status,
                "Started": run.started_at.strftime("%H:%M:%S") if run.started_at else "N/A",
                "Completed": run.completed_at.strftime("%H:%M:%S") if run.completed_at else "N/A"
            })

        df = pd.DataFrame(run_data)
        st.dataframe(df, use_container_width=True)

        # Status distribution
        status_counts = df["Status"].value_counts()
        col1, col2 = st.columns(2)
        with col1:
            st.bar_chart(status_counts)
        with col2:
            arch_counts = df["Architecture"].value_counts()
            st.bar_chart(arch_counts)
    else:
        st.info("No runs yet. Click 'Run Experiment' to start.")


def calculate_total_runs(config: Dict[str, Any]) -> int:
    """Calculate total number of runs for an experiment."""
    task_count = len(config.get("task_definitions", []))
    single_configs = len(config.get("agent_configs", []))
    multi_configs = len(config.get("multi_agent_configs", []))
    fault_configs = len(config.get("fault_configs", [])) + 1  # +1 for baseline
    repetitions = config.get("repetitions", 1)
    return task_count * (single_configs + multi_configs) * fault_configs * repetitions


def run_experiment_with_progress(experiment_id: str):
    """Run experiment with progress tracking."""
    progress_bar = st.progress(0)
    status_text = st.empty()
    metrics_placeholder = st.empty()

    try:
        # Create a callback for progress updates
        progress_data = {"completed": 0, "total": 0}

        def progress_callback(completed: int, total: int, message: str):
            progress_data["completed"] = completed
            progress_data["total"] = total
            progress_bar.progress(completed / total if total > 0 else 0)
            status_text.text(f"Progress: {completed}/{total} - {message}")

        status_text.text("Starting experiment...")
        results = experiment_manager.run_experiment(experiment_id, progress_callback)

        # Show final results
        status_text.text("✅ Experiment completed!")
        progress_bar.progress(1.0)

        # Display summary
        successful = sum(1 for r in results if r.success)
        failed = sum(1 for r in results if not r.success)

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Runs", len(results))
        with col2:
            st.metric("Successful", successful)
        with col3:
            st.metric("Failed", failed)

        # Show results table
        if results:
            result_data = []
            for r in results:
                result_data.append({
                    "Run ID": r.run_id.value[:8],
                    "Architecture": r.architecture.value,
                    "Recovery": r.recovery_mode.value,
                    "Fault": r.fault_category.value if r.fault_category else "none",
                    "Success": "✅" if r.success else "❌",
                    "Error": r.error[:50] + "..." if r.error and len(r.error) > 50 else (r.error or "")
                })
            st.dataframe(pd.DataFrame(result_data), use_container_width=True)

        st.balloons()

    except Exception as e:
        status_text.text(f"❌ Experiment failed: {e}")
        st.error(f"Experiment failed with error: {e}")


if __name__ == "__main__":
    render_run_experiments()