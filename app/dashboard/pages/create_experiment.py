"""Create Experiment page for AgentFailure Lab Dashboard."""

import streamlit as st
import json
from typing import Dict, Any, List, Optional

from app.storage.database import experiment_repo
from app.tasks.task_definitions import get_task, list_tasks, TASK_REGISTRY
from app.experiments.manager import experiment_manager
from app.faults.fault_engine import create_fault_config
from app.models import (
    ExperimentConfig, ExperimentId, AgentId, TaskId,
    ArchitectureType, RecoveryMode, FaultCategory, FaultSeverity,
    AgentConfig, MultiAgentConfig, RecoveryAction
)


def render_create_experiment():
    """Render the create experiment page."""
    st.title("🔬 Create Experiment")
    st.markdown("Configure and create a new reliability testing experiment.")

    # Experiment basic info
    st.subheader("📝 Basic Information")
    col1, col2 = st.columns(2)
    with col1:
        exp_name = st.text_input("Experiment Name", value="my_experiment")
    with col2:
        exp_desc = st.text_area("Description", value="AgentFailure Lab experiment")

    # Task selection
    st.subheader("🎯 Task Configuration")
    available_tasks = list_tasks()
    selected_tasks = st.multiselect(
        "Select Tasks",
        available_tasks,
        default=[available_tasks[0]] if available_tasks else []
    )

    # Show task details
    for task_name in selected_tasks:
        with st.expander(f"Task: {task_name}"):
            task = get_task(task_name)
            st.write(f"**Description:** {task.description}")
            st.write(f"**Steps:** {len(task.steps)}")
            st.write(f"**Difficulty:** {task.metadata.get('difficulty', 'unknown')}")
            st.write(f"**Category:** {task.metadata.get('category', 'unknown')}")

    # Architecture configuration
    st.subheader("🏗️ Architecture Configuration")

    # Single agent configs
    st.write("**Single Agent Configurations**")
    single_configs = []

    col1, col2 = st.columns(2)
    with col1:
        include_single_no_recovery = st.checkbox("Single Agent - No Recovery", value=True)
    with col2:
        include_single_with_recovery = st.checkbox("Single Agent - With Recovery", value=True)

    if include_single_no_recovery:
        single_configs.append({
            "name": "single_no_recovery",
            "recovery_mode": "none",
            "recovery_strategies": []
        })

    if include_single_with_recovery:
        recovery_level = st.selectbox(
            "Recovery Level (Single Agent)",
            ["basic", "advanced"],
            index=0
        )
        if recovery_level == "basic":
            strategies = [RecoveryAction.RETRY, RecoveryAction.EXPONENTIAL_BACKOFF, RecoveryAction.GRACEFUL_FAILURE]
        else:
            strategies = [RecoveryAction.RETRY, RecoveryAction.EXPONENTIAL_BACKOFF,
                         RecoveryAction.INPUT_VALIDATION, RecoveryAction.ALTERNATIVE_TOOL,
                         RecoveryAction.REPLANNING, RecoveryAction.RESULT_VERIFICATION,
                         RecoveryAction.GRACEFUL_FAILURE]
        single_configs.append({
            "name": "single_with_recovery",
            "recovery_mode": recovery_level,
            "recovery_strategies": [s.value for s in strategies]
        })

    # Multi-agent configs
    st.write("**Multi-Agent Configurations**")
    multi_configs = []

    col3, col4 = st.columns(2)
    with col3:
        include_multi_no_recovery = st.checkbox("Multi Agent - No Recovery", value=True)
    with col4:
        include_multi_with_recovery = st.checkbox("Multi Agent - With Recovery", value=True)

    num_workers = st.number_input("Number of Workers", min_value=1, max_value=5, value=2)

    if include_multi_no_recovery:
        multi_configs.append({
            "name": "multi_no_recovery",
            "recovery_mode": "none",
            "recovery_strategies": [],
            "num_workers": num_workers
        })

    if include_multi_with_recovery:
        recovery_level = st.selectbox(
            "Recovery Level (Multi Agent)",
            ["basic", "advanced"],
            index=0,
            key="multi_recovery_level"
        )
        if recovery_level == "basic":
            strategies = [RecoveryAction.RETRY, RecoveryAction.EXPONENTIAL_BACKOFF, RecoveryAction.GRACEFUL_FAILURE]
        else:
            strategies = [RecoveryAction.RETRY, RecoveryAction.EXPONENTIAL_BACKOFF,
                         RecoveryAction.INPUT_VALIDATION, RecoveryAction.ALTERNATIVE_TOOL,
                         RecoveryAction.REPLANNING, RecoveryAction.RESULT_VERIFICATION,
                         RecoveryAction.GRACEFUL_FAILURE]
        multi_configs.append({
            "name": "multi_with_recovery",
            "recovery_mode": recovery_level,
            "recovery_strategies": [s.value for s in strategies],
            "num_workers": num_workers
        })

    # Fault injection configuration
    st.subheader("💥 Fault Injection")

    fault_categories = [fc.value for fc in FaultCategory]
    selected_faults = st.multiselect(
        "Fault Categories to Inject",
        fault_categories,
        default=["http_500", "timeout", "missing_fields"]
    )

    col1, col2 = st.columns(2)
    with col1:
        fault_probability = st.slider("Fault Probability", 0.0, 1.0, 1.0, 0.1)
    with col2:
        fault_severity = st.selectbox("Fault Severity", [s.value for s in FaultSeverity], index=1)

    target_tools = ["api_data_retrieval", "database_storage", "data_transformation",
                   "file_retrieval", "validation"]
    target_tool = st.selectbox("Target Tool", target_tools)

    # Experiment parameters
    st.subheader("⚙️ Experiment Parameters")
    col1, col2, col3 = st.columns(3)
    with col1:
        repetitions = st.number_input("Repetitions per Configuration", 1, 20, 3)
    with col2:
        random_seed = st.number_input("Random Seed", 0, 10000, 42)
    with col3:
        max_concurrent = st.number_input("Max Concurrent Runs", 1, 10, 1)

    # Advanced options
    with st.expander("Advanced Options"):
        timeout = st.number_input("Timeout (seconds)", 30, 3600, 300)
        mock_mode = st.checkbox("Mock Mode (No API Calls)", value=True)
        max_iterations = st.number_input("Max Iterations", 1, 1000, 100)
        max_model_calls = st.number_input("Max Model Calls", 1, 10000, 500)

    # Create experiment button
    st.divider()
    if st.button("🚀 Create Experiment", type="primary", use_container_width=True):
        if not selected_tasks:
            st.error("Please select at least one task")
            return

        if not single_configs and not multi_configs:
            st.error("Please enable at least one architecture configuration")
            return

        try:
            with st.spinner("Creating experiment..."):
                # Build experiment config
                task_defs = [get_task(t) for t in selected_tasks]

                # Build agent configs
                agent_configs = []
                for sc in single_configs:
                    strategies = [RecoveryAction(s) for s in sc["recovery_strategies"]]
                    agent_configs.append(AgentConfig(
                        agent_id=AgentId(),
                        architecture=ArchitectureType.SINGLE_AGENT,
                        name=sc["name"],
                        role="single",
                        recovery_mode=RecoveryMode(sc["recovery_mode"]),
                        recovery_strategies=strategies,
                        max_retries=3,
                        timeout_seconds=30.0,
                        metadata={"seed": random_seed}
                    ))

                multi_agent_configs = []
                for mc in multi_configs:
                    strategies = [RecoveryAction(s) for s in mc["recovery_strategies"]]

                    planner = AgentConfig(
                        agent_id=AgentId(),
                        architecture=ArchitectureType.MULTI_AGENT,
                        name=f"planner_{mc['name']}",
                        role="planner",
                        recovery_mode=RecoveryMode(mc["recovery_mode"]),
                        recovery_strategies=strategies,
                        max_retries=3,
                        timeout_seconds=30.0,
                        metadata={"seed": random_seed}
                    )

                    workers = []
                    for i in range(mc["num_workers"]):
                        workers.append(AgentConfig(
                            agent_id=AgentId(),
                            architecture=ArchitectureType.MULTI_AGENT,
                            name=f"worker_{i}_{mc['name']}",
                            role="worker",
                            recovery_mode=RecoveryMode(mc["recovery_mode"]),
                            recovery_strategies=strategies,
                            max_retries=3,
                            timeout_seconds=30.0,
                            metadata={"seed": random_seed + i + 1}
                        ))

                    aggregator = AgentConfig(
                        agent_id=AgentId(),
                        architecture=ArchitectureType.MULTI_AGENT,
                        name=f"aggregator_{mc['name']}",
                        role="aggregator",
                        recovery_mode=RecoveryMode(mc["recovery_mode"]),
                        recovery_strategies=strategies,
                        max_retries=3,
                        timeout_seconds=30.0,
                        metadata={"seed": random_seed + mc["num_workers"] + 1}
                    )

                    multi_agent_configs.append(MultiAgentConfig(
                        planner=planner,
                        workers=workers,
                        aggregator=aggregator,
                        communication_overhead_ms=10.0
                    ))

                # Build fault configs
                fault_configs = []
                for fc in selected_faults:
                    fault_configs.append(create_fault_config(
                        category=FaultCategory(fc),
                        target_tool=target_tool,
                        severity=FaultSeverity(fault_severity),
                        probability=fault_probability,
                        seed=random_seed
                    ))

                config = ExperimentConfig(
                    experiment_id=ExperimentId(),
                    name=exp_name,
                    description=exp_desc,
                    task_definitions=task_defs,
                    agent_configs=agent_configs,
                    multi_agent_configs=multi_agent_configs,
                    fault_configs=fault_configs,
                    repetitions=repetitions,
                    random_seed=random_seed,
                    max_concurrent_runs=max_concurrent,
                    timeout_seconds=timeout,
                    mock_mode=mock_mode
                )

                exp_id = experiment_manager.create_experiment(config)

                st.success(f"✅ Experiment created successfully!")
                st.info(f"Experiment ID: {exp_id.value}")
                st.balloons()

        except Exception as e:
            st.error(f"Failed to create experiment: {e}")

    # Quick experiment presets
    st.divider()
    st.subheader("⚡ Quick Presets")

    preset_col1, preset_col2, preset_col3 = st.columns(3)

    with preset_col1:
        if st.button("📊 Standard Comparison", use_container_width=True):
            st.info("This would create a standard 4-configuration experiment with 3 fault types and 5 repetitions")

    with preset_col2:
        if st.button("🔬 Stress Test", use_container_width=True):
            st.info("This would create a stress test with all fault categories and 10 repetitions")

    with preset_col3:
        if st.button("⚡ Quick Test", use_container_width=True):
            st.info("This would create a quick test with 1 fault type and 2 repetitions")


if __name__ == "__main__":
    render_create_experiment()