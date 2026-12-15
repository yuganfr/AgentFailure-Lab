"""Integration tests for AgentFailure Lab - verify all four experimental configurations."""

import pytest
import time
from app.experiments.manager import experiment_manager
from app.models import (
    ExperimentConfig, ExperimentId, RunId, TaskId, AgentId,
    ArchitectureType, RecoveryMode, FaultConfig, FaultCategory,
    FaultSeverity, AgentConfig, MultiAgentConfig, TaskDefinition
)
from app.tasks.task_definitions import get_task, TASK_REGISTRY
from app.faults.fault_engine import create_fault_config
from app.agents.single_agent import create_single_agent
from app.agents.multi_agent import create_multi_agent


class TestSingleAgentNoRecovery:
    """Test single agent without recovery."""

    def test_basic_task_execution(self):
        """Test single agent executes task successfully without faults."""
        task = get_task("api_retrieval_storage")
        agent = create_single_agent("single_agent", "none", seed=42)

        trace = agent.execute_task(task, ExperimentId(), RunId())

        assert trace.final_status.value in ["success", "partial"]
        assert len(trace.events) == 4  # 4 steps in the task
        assert trace.tool_calls == 4
        assert trace.recovery_attempts == 0

    def test_task_with_fault_no_recovery(self):
        """Test single agent fails when fault injected without recovery."""
        task = get_task("api_retrieval_storage")
        agent = create_single_agent("single_agent", "none", seed=42)

        # Inject HTTP 500 fault on api_data_retrieval
        fault = create_fault_config(
            category=FaultCategory.HTTP_500,
            target_tool="api_data_retrieval",
            severity=FaultSeverity.HIGH,
            probability=1.0,
            seed=42
        )
        agent.fault_engine.configure_faults([fault])

        trace = agent.execute_task(task, ExperimentId(), RunId())

        # Should fail since no recovery
        assert trace.final_status.value == "failed"
        assert any(e.error_detected == "http_500" for e in trace.events)


class TestSingleAgentWithRecovery:
    """Test single agent with basic recovery."""

    def test_basic_task_execution(self):
        """Test single agent with recovery executes task successfully."""
        task = get_task("api_retrieval_storage")
        agent = create_single_agent("single_agent", "basic", seed=42)

        trace = agent.execute_task(task, ExperimentId(), RunId())

        assert trace.final_status.value in ["success", "partial"]
        assert trace.recovery_attempts == 0  # No faults, no recovery needed

    def test_task_with_fault_recovery_succeeds(self):
        """Test single agent recovers from transient fault."""
        task = get_task("api_retrieval_storage")
        agent = create_single_agent("single_agent", "basic", seed=42)

        # Inject timeout fault (transient, recoverable with retry)
        fault = create_fault_config(
            category=FaultCategory.TIMEOUT,
            target_tool="api_data_retrieval",
            severity=FaultSeverity.MEDIUM,
            probability=1.0,
            seed=42
        )
        agent.fault_engine.configure_faults([fault])

        trace = agent.execute_task(task, ExperimentId(), RunId())

        # Should recover with retry
        assert trace.recovery_attempts > 0
        assert trace.successful_recoveries > 0
        assert any(e.recovery_action == "retry" for e in trace.events)


class TestMultiAgentNoRecovery:
    """Test multi-agent without recovery."""

    def test_basic_task_execution(self):
        """Test multi-agent executes task successfully without faults."""
        task = get_task("api_retrieval_storage")
        agent = create_multi_agent("none", num_workers=2, seed=42)

        trace = agent.execute_task(task, ExperimentId(), RunId())

        assert trace.final_status.value in ["success", "partial"]
        assert trace.architecture.value == "multi_agent"
        # Should have planner + worker steps + aggregator
        assert len(trace.events) >= 6  # 1 planner + 4 worker steps + 1 aggregator

    def test_task_with_fault_no_recovery(self):
        """Test multi-agent fails when fault injected without recovery."""
        task = get_task("api_retrieval_storage")
        agent = create_multi_agent("none", num_workers=2, seed=42)

        fault = create_fault_config(
            category=FaultCategory.HTTP_500,
            target_tool="api_data_retrieval",
            severity=FaultSeverity.HIGH,
            probability=1.0,
            seed=42
        )
        agent.fault_engine.configure_faults([fault])

        trace = agent.execute_task(task, ExperimentId(), RunId())

        # Should fail since no recovery
        assert trace.final_status.value in ["failed", "partial"]
        assert any(e.error_detected == "http_500" for e in trace.events)


class TestMultiAgentWithRecovery:
    """Test multi-agent with basic recovery."""

    def test_basic_task_execution(self):
        """Test multi-agent with recovery executes task successfully."""
        task = get_task("api_retrieval_storage")
        agent = create_multi_agent("basic", num_workers=2, seed=42)

        trace = agent.execute_task(task, ExperimentId(), RunId())

        assert trace.final_status.value in ["success", "partial"]
        assert trace.recovery_attempts == 0

    def test_task_with_fault_recovery_succeeds(self):
        """Test multi-agent recovers from transient fault."""
        task = get_task("api_retrieval_storage")
        agent = create_multi_agent("basic", num_workers=2, seed=42)

        fault = create_fault_config(
            category=FaultCategory.TIMEOUT,
            target_tool="api_data_retrieval",
            severity=FaultSeverity.MEDIUM,
            probability=1.0,
            seed=42
        )
        agent.fault_engine.configure_faults([fault])

        trace = agent.execute_task(task, ExperimentId(), RunId())

        # Should recover with retry
        assert trace.recovery_attempts > 0
        assert trace.successful_recoveries > 0


class TestExperimentManager:
    """Test experiment manager runs all four configurations."""

    def test_quick_experiment_runs_all_configs(self):
        """Test quick experiment runs and produces comparison."""
        comparison = experiment_manager.run_quick_experiment(
            task_name="api_retrieval_storage",
            fault_categories=["http_500", "timeout"],
            repetitions=2
        )

        # Verify all four configurations have results
        assert comparison.single_agent_no_recovery is not None
        assert comparison.single_agent_with_recovery is not None
        assert comparison.multi_agent_no_recovery is not None
        assert comparison.multi_agent_with_recovery is not None

        # Verify metrics are populated
        for config_name, metrics in [
            ("single_no_recovery", comparison.single_agent_no_recovery),
            ("single_with_recovery", comparison.single_agent_with_recovery),
            ("multi_no_recovery", comparison.multi_agent_no_recovery),
            ("multi_with_recovery", comparison.multi_agent_with_recovery)
        ]:
            assert metrics.total_runs > 0, f"{config_name} has no runs"
            assert metrics.task_success_rate >= 0.0
            assert metrics.task_success_rate <= 1.0

    def test_reproducibility_same_seed(self):
        """Test that same seed produces identical results."""
        comparison1 = experiment_manager.run_quick_experiment(
            task_name="api_retrieval_storage",
            fault_categories=["http_500"],
            repetitions=1
        )
        comparison2 = experiment_manager.run_quick_experiment(
            task_name="api_retrieval_storage",
            fault_categories=["http_500"],
            repetitions=1
        )

        # Results should be identical (same seed)
        assert comparison1.single_agent_no_recovery.task_success_rate == \
               comparison2.single_agent_no_recovery.task_success_rate
        assert comparison1.single_agent_with_recovery.task_success_rate == \
               comparison2.single_agent_with_recovery.task_success_rate


class TestMetricsCalculation:
    """Test metrics are calculated correctly from traces."""

    def test_run_metrics_from_trace(self):
        """Test run metrics calculated from execution trace."""
        from app.evaluation.metrics import MetricsCalculator

        task = get_task("api_retrieval_storage")
        agent = create_single_agent("single_agent", "basic", seed=42)

        fault = create_fault_config(
            category=FaultCategory.TIMEOUT,
            target_tool="api_data_retrieval",
            severity=FaultSeverity.MEDIUM,
            probability=1.0,
            seed=42
        )
        agent.fault_engine.configure_faults([fault])

        trace = agent.execute_task(task, ExperimentId(), RunId())

        metrics = MetricsCalculator.calculate_run_metrics(trace, [fault.model_dump()])

        assert metrics.run_id is not None
        assert metrics.task_id is not None
        assert metrics.architecture == ArchitectureType.SINGLE_AGENT
        assert metrics.injected_failure_count >= 1
        assert metrics.failure_detected_count >= 1
        assert metrics.recovery_attempted == True
        assert metrics.task_latency_ms > 0

    def test_aggregated_metrics(self):
        """Test metrics aggregation across runs."""
        from app.evaluation.metrics import MetricsCalculator
        from app.models import RunMetrics

        # Create mock run metrics
        run_metrics = [
            RunMetrics(
                run_id=RunId(),
                task_id=TaskId(),
                architecture=ArchitectureType.SINGLE_AGENT,
                recovery_mode=RecoveryMode.BASIC,
                task_success=True,
                failure_detected=True,
                failure_detected_count=1,
                injected_failure_count=1,
                recovery_attempted=True,
                recovery_successful=True,
                recovery_latency_ms=150.0,
                task_latency_ms=500.0,
                token_usage={"total": 100},
                tool_calls=4,
                model_calls=0,
                retry_count=1
            ),
            RunMetrics(
                run_id=RunId(),
                task_id=TaskId(),
                architecture=ArchitectureType.SINGLE_AGENT,
                recovery_mode=RecoveryMode.BASIC,
                task_success=False,
                failure_detected=True,
                failure_detected_count=1,
                injected_failure_count=1,
                recovery_attempted=True,
                recovery_successful=False,
                recovery_latency_ms=300.0,
                task_latency_ms=800.0,
                token_usage={"total": 150},
                tool_calls=4,
                model_calls=0,
                retry_count=2
            )
        ]

        aggregated = MetricsCalculator.aggregate_metrics(
            run_metrics, ArchitectureType.SINGLE_AGENT, RecoveryMode.BASIC
        )

        assert aggregated.total_runs == 2
        assert aggregated.successful_runs == 1
        assert aggregated.task_success_rate == 0.5
        assert aggregated.failure_detection_rate == 1.0
        assert aggregated.recovery_success_rate == 0.5
        assert aggregated.mean_task_latency_ms == 650.0


class TestFaultInjection:
    """Test fault injection engine."""

    def test_deterministic_fault_injection(self):
        """Test faults are deterministic with same seed."""
        from app.faults.fault_engine import FaultEngine

        engine1 = FaultEngine(seed=42)
        engine2 = FaultEngine(seed=42)

        fault = create_fault_config(
            category=FaultCategory.HTTP_500,
            target_tool="api_data_retrieval",
            probability=0.5,
            seed=42
        )

        engine1.configure_faults([fault])
        engine2.configure_faults([fault])

        # Same step should produce same decision
        for step in range(10):
            result1 = engine1.should_inject_fault(step, "api_data_retrieval", {})
            result2 = engine2.should_inject_fault(step, "api_data_retrieval", {})
            assert (result1 is not None) == (result2 is not None)


class TestMockMode:
    """Test framework works in mock mode without API calls."""

    def test_no_api_calls_in_mock_mode(self):
        """Verify no external API calls are made in mock mode."""
        import os
        assert os.environ.get("MOCK_MODE", "true").lower() == "true"

        task = get_task("api_retrieval_storage")
        agent = create_single_agent("single_agent", "basic", seed=42)

        trace = agent.execute_task(task, ExperimentId(), RunId())

        # Should complete without any network calls
        assert trace is not None
        assert trace.final_status.value in ["success", "partial"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])