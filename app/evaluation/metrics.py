"""Evaluation Engine for AgentFailure Lab."""

from typing import Dict, Any, List, Optional, Tuple
from pydantic import BaseModel, Field
from dataclasses import dataclass
from datetime import datetime
import statistics
import math
from collections import defaultdict

from app.models import (
    ExecutionTrace, ExecutionEvent, RunMetrics, AggregatedMetrics,
    ComparisonResult, TaskStatus, ArchitectureType, RecoveryMode,
    FaultCategory, ExperimentId, RunId, TaskId
)
from app.storage.database import (
    db_manager, experiment_repo, run_repo, metrics_repo,
    fault_log_repo, recovery_log_repo,
    ExperimentModel, RunModel, RunMetricsModel, AggregatedMetricsModel
)


class MetricsCalculator:
    """Calculates evaluation metrics from execution traces."""

    @staticmethod
    def calculate_run_metrics(trace: ExecutionTrace,
                              fault_configs: List[Dict[str, Any]] = None) -> RunMetrics:
        """Calculate metrics for a single run from its execution trace."""
        fault_configs = fault_configs or []

        # Count injected failures
        injected_failures = len([e for e in trace.events if e.fault_injected is not None])

        # Count detected failures
        detected_failures = len([e for e in trace.events if e.error_detected is not None])

        # Recovery metrics
        recovery_attempted = any(e.recovery_action is not None for e in trace.events)
        recovery_successful = any(e.recovery_success is True for e in trace.events)

        # Recovery latency (time from failure to recovery)
        recovery_latencies = []
        for event in trace.events:
            if event.recovery_success is True and event.recovery_action is not None:
                # Find the corresponding failure event
                for prev_event in trace.events:
                    if (prev_event.step_number == event.step_number and
                        prev_event.error_detected is not None and
                        prev_event.recovery_action is None):
                        recovery_latencies.append(event.latency_ms)
                        break

        mean_recovery_latency = statistics.mean(recovery_latencies) if recovery_latencies else 0.0

        # Task success
        task_success = trace.final_status == TaskStatus.SUCCESS

        # Token usage
        token_usage = trace.total_token_usage

        # Tool and model calls
        tool_calls = trace.tool_calls
        model_calls = trace.model_calls

        # Retry count
        retry_count = len([e for e in trace.events if e.recovery_action == "retry"])

        # False recovery (recovery attempted but task still failed)
        false_recovery = recovery_attempted and not task_success

        # Unnecessary retry (retry on non-transient error)
        unnecessary_retry = len([
            e for e in trace.events
            if e.recovery_action == "retry" and e.fault_injected
            and e.fault_injected.category in [FaultCategory.INCORRECT_RESPONSE, FaultCategory.CONTRADICTORY_INSTRUCTIONS]
        ])

        # Verification success (for multi-agent)
        verification_success = any(
            e.tool_name == "aggregation" and e.status == TaskStatus.SUCCESS
            for e in trace.events
        )

        # Graceful failure
        graceful_failure = any(
            e.recovery_action == "graceful_failure" for e in trace.events
        )

        # Failure propagation (how many subsequent steps affected)
        failure_propagation = 0
        for i, event in enumerate(trace.events):
            if event.error_detected is not None:
                # Count subsequent failed steps
                for j in range(i + 1, len(trace.events)):
                    if trace.events[j].error_detected is not None:
                        failure_propagation += 1
                    else:
                        break

        return RunMetrics(
            run_id=trace.run_id,
            task_id=trace.task_id,
            architecture=trace.architecture,
            recovery_mode=RecoveryMode.NONE,  # Will be set by caller
            fault_category=None,  # Will be set by caller
            task_success=task_success,
            failure_detected=detected_failures > 0,
            failure_detected_count=detected_failures,
            injected_failure_count=injected_failures,
            recovery_attempted=recovery_attempted,
            recovery_successful=recovery_successful,
            recovery_latency_ms=mean_recovery_latency,
            task_latency_ms=trace.total_latency_ms,
            token_usage=token_usage,
            tool_calls=tool_calls,
            model_calls=model_calls,
            retry_count=retry_count,
            false_recovery_count=1 if false_recovery else 0,
            unnecessary_retry_count=unnecessary_retry,
            verification_success=verification_success,
            graceful_failure=graceful_failure,
            failure_propagation_count=failure_propagation
        )

    @staticmethod
    def aggregate_metrics(run_metrics: List[RunMetrics],
                          architecture: ArchitectureType,
                          recovery_mode: RecoveryMode,
                          fault_category: Optional[FaultCategory] = None,
                          experiment_id: Optional[ExperimentId] = None) -> AggregatedMetrics:
        """Aggregate metrics across multiple runs."""
        if not run_metrics:
            return AggregatedMetrics(
                experiment_id=experiment_id or ExperimentId(),
                architecture=architecture,
                recovery_mode=recovery_mode,
                fault_category=fault_category
            )

        total_runs = len(run_metrics)
        successful_runs = sum(1 for m in run_metrics if m.task_success)

        # Task success rate
        task_success_rate = successful_runs / total_runs if total_runs > 0 else 0.0

        # Failure detection rate
        total_injected = sum(m.injected_failure_count for m in run_metrics)
        total_detected = sum(m.failure_detected_count for m in run_metrics)
        failure_detection_rate = total_detected / total_injected if total_injected > 0 else 0.0

        # Recovery success rate
        recovery_eligible = sum(1 for m in run_metrics if m.injected_failure_count > 0)
        recovery_successful = sum(1 for m in run_metrics if m.recovery_successful)
        recovery_success_rate = recovery_successful / recovery_eligible if recovery_eligible > 0 else 0.0

        # Latency metrics
        task_latencies = [m.task_latency_ms for m in run_metrics]
        mean_task_latency = statistics.mean(task_latencies) if task_latencies else 0.0
        std_task_latency = statistics.stdev(task_latencies) if len(task_latencies) > 1 else 0.0

        recovery_latencies = [m.recovery_latency_ms for m in run_metrics if m.recovery_latency_ms > 0]
        mean_recovery_latency = statistics.mean(recovery_latencies) if recovery_latencies else 0.0

        # Token usage
        total_tokens = defaultdict(int)
        for m in run_metrics:
            for k, v in m.token_usage.items():
                total_tokens[k] += v

        # Other metrics
        mean_tool_calls = statistics.mean([m.tool_calls for m in run_metrics]) if run_metrics else 0.0
        mean_model_calls = statistics.mean([m.model_calls for m in run_metrics]) if run_metrics else 0.0
        mean_retry_count = statistics.mean([m.retry_count for m in run_metrics]) if run_metrics else 0.0

        false_recovery_rate = sum(m.false_recovery_count for m in run_metrics) / total_runs
        unnecessary_retry_rate = sum(m.unnecessary_retry_count for m in run_metrics) / total_runs
        verification_success_rate = sum(1 for m in run_metrics if m.verification_success) / total_runs
        graceful_failure_rate = sum(1 for m in run_metrics if m.graceful_failure) / total_runs
        mean_failure_propagation = statistics.mean([m.failure_propagation_count for m in run_metrics]) if run_metrics else 0.0

        # Confidence interval (95% for task success rate)
        ci = None
        if total_runs > 0:
            p = task_success_rate
            se = math.sqrt(p * (1 - p) / total_runs)
            margin = 1.96 * se
            ci = {
                "lower": max(0, p - margin),
                "upper": min(1, p + margin),
                "mean": p
            }

        return AggregatedMetrics(
            experiment_id=experiment_id or ExperimentId(),
            architecture=architecture,
            recovery_mode=recovery_mode,
            fault_category=fault_category,
            total_runs=total_runs,
            successful_runs=successful_runs,
            task_success_rate=task_success_rate,
            failure_detection_rate=failure_detection_rate,
            recovery_success_rate=recovery_success_rate,
            mean_recovery_latency_ms=mean_recovery_latency,
            mean_task_latency_ms=mean_task_latency,
            std_task_latency_ms=std_task_latency,
            total_token_usage=dict(total_tokens),
            mean_tool_calls=mean_tool_calls,
            mean_model_calls=mean_model_calls,
            mean_retry_count=mean_retry_count,
            false_recovery_rate=false_recovery_rate,
            unnecessary_retry_rate=unnecessary_retry_rate,
            verification_success_rate=verification_success_rate,
            graceful_failure_rate=graceful_failure_rate,
            mean_failure_propagation=mean_failure_propagation,
            confidence_interval_95=ci
        )

    @staticmethod
    def compare_architectures(experiment_id: ExperimentId,
                              single_no_recovery: List[RunMetrics],
                              single_with_recovery: List[RunMetrics],
                              multi_no_recovery: List[RunMetrics],
                              multi_with_recovery: List[RunMetrics]) -> ComparisonResult:
        """Compare all four experimental configurations."""
        return ComparisonResult(
            experiment_id=experiment_id,
            single_agent_no_recovery=MetricsCalculator.aggregate_metrics(
                single_no_recovery, ArchitectureType.SINGLE_AGENT, RecoveryMode.NONE, experiment_id=experiment_id
            ),
            single_agent_with_recovery=MetricsCalculator.aggregate_metrics(
                single_with_recovery, ArchitectureType.SINGLE_AGENT, RecoveryMode.BASIC, experiment_id=experiment_id
            ),
            multi_agent_no_recovery=MetricsCalculator.aggregate_metrics(
                multi_no_recovery, ArchitectureType.MULTI_AGENT, RecoveryMode.NONE, experiment_id=experiment_id
            ),
            multi_agent_with_recovery=MetricsCalculator.aggregate_metrics(
                multi_with_recovery, ArchitectureType.MULTI_AGENT, RecoveryMode.BASIC, experiment_id=experiment_id
            )
        )


class ExperimentEvaluator:
    """Evaluates experiments and stores results."""

    def __init__(self):
        self.calculator = MetricsCalculator()

    def evaluate_run(self, trace: ExecutionTrace, fault_configs: List[Dict[str, Any]],
                     architecture: ArchitectureType, recovery_mode: RecoveryMode,
                     fault_category: Optional[FaultCategory] = None) -> RunMetrics:
        """Evaluate a single run and store metrics."""
        metrics = self.calculator.calculate_run_metrics(trace, fault_configs)
        metrics.architecture = architecture
        metrics.recovery_mode = recovery_mode
        metrics.fault_category = fault_category

        # Store in database
        self._store_run_metrics(metrics, trace)

        return metrics

    def _store_run_metrics(self, metrics: RunMetrics, trace: ExecutionTrace) -> None:
        """Store run metrics in database."""
        metrics_data = {
            "run_id": metrics.run_id.value,
            "task_id": metrics.task_id.value,
            "architecture": metrics.architecture.value,
            "recovery_mode": metrics.recovery_mode.value,
            "fault_category": metrics.fault_category.value if metrics.fault_category else None,
            "task_success": metrics.task_success,
            "failure_detected": metrics.failure_detected,
            "failure_detected_count": metrics.failure_detected_count,
            "injected_failure_count": metrics.injected_failure_count,
            "recovery_attempted": metrics.recovery_attempted,
            "recovery_successful": metrics.recovery_successful,
            "recovery_latency_ms": metrics.recovery_latency_ms,
            "task_latency_ms": metrics.task_latency_ms,
            "token_usage_json": metrics.token_usage,
            "tool_calls": metrics.tool_calls,
            "model_calls": metrics.model_calls,
            "retry_count": metrics.retry_count,
            "false_recovery_count": metrics.false_recovery_count,
            "unnecessary_retry_count": metrics.unnecessary_retry_count,
            "verification_success": metrics.verification_success,
            "graceful_failure": metrics.graceful_failure,
            "failure_propagation_count": metrics.failure_propagation_count
        }
        metrics_repo.save_run_metrics(metrics_data)

        # Store fault injection logs
        for event in trace.events:
            if event.fault_injected:
                fault_log_repo.log_fault(metrics.run_id.value, {
                    "fault_id": event.fault_injected.fault_id.value,
                    "category": event.fault_injected.category.value,
                    "severity": event.fault_injected.severity.value,
                    "tool_name": event.tool_name,
                    "step": event.step_number,
                    "original_output_json": event.output_data,
                    "modified_output_json": event.output_data  # Simplified
                })

            if event.recovery_action:
                recovery_log_repo.log_attempt(metrics.run_id.value, {
                    "attempt_id": f"rec_{event.event_id}",
                    "fault_category": event.error_detected or "unknown",
                    "fault_severity": "medium",
                    "recovery_action": event.recovery_action.value,
                    "success": event.recovery_success or False,
                    "latency_ms": event.latency_ms,
                    "tool_name": event.tool_name,
                    "step_number": event.step_number,
                    "details_json": {}
                })

    def evaluate_experiment(self, experiment_id: ExperimentId) -> ComparisonResult:
        """Evaluate all runs in an experiment and produce comparison."""
        # Get all runs for this experiment
        runs = run_repo.list_by_experiment(experiment_id.value)
        run_metrics_list = []

        for run in runs:
            metrics = metrics_repo.get_run_metrics(run.id)
            if metrics:
                run_metrics_list.append(RunMetrics(
                    run_id=RunId(value=metrics.run_id),
                    task_id=TaskId(value=metrics.task_id),
                    architecture=ArchitectureType(metrics.architecture),
                    recovery_mode=RecoveryMode(metrics.recovery_mode),
                    fault_category=FaultCategory(metrics.fault_category) if metrics.fault_category else None,
                    task_success=metrics.task_success,
                    failure_detected=metrics.failure_detected,
                    failure_detected_count=metrics.failure_detected_count,
                    injected_failure_count=metrics.injected_failure_count,
                    recovery_attempted=metrics.recovery_attempted,
                    recovery_successful=metrics.recovery_successful,
                    recovery_latency_ms=metrics.recovery_latency_ms,
                    task_latency_ms=metrics.task_latency_ms,
                    token_usage=metrics.token_usage_json,
                    tool_calls=metrics.tool_calls,
                    model_calls=metrics.model_calls,
                    retry_count=metrics.retry_count,
                    false_recovery_count=metrics.false_recovery_count,
                    unnecessary_retry_count=metrics.unnecessary_retry_count,
                    verification_success=metrics.verification_success,
                    graceful_failure=metrics.graceful_failure,
                    failure_propagation_count=metrics.failure_propagation_count
                ))

        # Group by configuration
        single_no_recovery = [m for m in run_metrics_list
                              if m.architecture == ArchitectureType.SINGLE_AGENT and m.recovery_mode == RecoveryMode.NONE]
        single_with_recovery = [m for m in run_metrics_list
                                if m.architecture == ArchitectureType.SINGLE_AGENT and m.recovery_mode != RecoveryMode.NONE]
        multi_no_recovery = [m for m in run_metrics_list
                             if m.architecture == ArchitectureType.MULTI_AGENT and m.recovery_mode == RecoveryMode.NONE]
        multi_with_recovery = [m for m in run_metrics_list
                               if m.architecture == ArchitectureType.MULTI_AGENT and m.recovery_mode != RecoveryMode.NONE]

        # Aggregate each group
        single_no_recovery_agg = self.calculator.aggregate_metrics(
            single_no_recovery, ArchitectureType.SINGLE_AGENT, RecoveryMode.NONE, experiment_id=experiment_id
        )
        single_with_recovery_agg = self.calculator.aggregate_metrics(
            single_with_recovery, ArchitectureType.SINGLE_AGENT, RecoveryMode.BASIC, experiment_id=experiment_id
        )
        multi_no_recovery_agg = self.calculator.aggregate_metrics(
            multi_no_recovery, ArchitectureType.MULTI_AGENT, RecoveryMode.NONE, experiment_id=experiment_id
        )
        multi_with_recovery_agg = self.calculator.aggregate_metrics(
            multi_with_recovery, ArchitectureType.MULTI_AGENT, RecoveryMode.BASIC, experiment_id=experiment_id
        )

        # Store aggregated metrics
        for agg in [single_no_recovery_agg, single_with_recovery_agg, multi_no_recovery_agg, multi_with_recovery_agg]:
            if agg.total_runs > 0:
                metrics_repo.save_aggregated_metrics({
                    "id": f"{experiment_id.value}_{agg.architecture.value}_{agg.recovery_mode.value}_{agg.fault_category.value if agg.fault_category else 'none'}",
                    "experiment_id": experiment_id.value,
                    "architecture": agg.architecture.value,
                    "recovery_mode": agg.recovery_mode.value,
                    "fault_category": agg.fault_category.value if agg.fault_category else None,
                    "total_runs": agg.total_runs,
                    "successful_runs": agg.successful_runs,
                    "task_success_rate": agg.task_success_rate,
                    "failure_detection_rate": agg.failure_detection_rate,
                    "recovery_success_rate": agg.recovery_success_rate,
                    "mean_recovery_latency_ms": agg.mean_recovery_latency_ms,
                    "mean_task_latency_ms": agg.mean_task_latency_ms,
                    "std_task_latency_ms": agg.std_task_latency_ms,
                    "total_token_usage_json": agg.total_token_usage,
                    "mean_tool_calls": agg.mean_tool_calls,
                    "mean_model_calls": agg.mean_model_calls,
                    "mean_retry_count": agg.mean_retry_count,
                    "false_recovery_rate": agg.false_recovery_rate,
                    "unnecessary_retry_rate": agg.unnecessary_retry_rate,
                    "verification_success_rate": agg.verification_success_rate,
                    "graceful_failure_rate": agg.graceful_failure_rate,
                    "mean_failure_propagation": agg.mean_failure_propagation,
                    "confidence_interval_json": agg.confidence_interval_95
                })

        return ComparisonResult(
            experiment_id=experiment_id,
            single_agent_no_recovery=single_no_recovery_agg,
            single_agent_with_recovery=single_with_recovery_agg,
            multi_agent_no_recovery=multi_no_recovery_agg,
            multi_agent_with_recovery=multi_with_recovery_agg
        )

    def get_comparison_data(self, experiment_id: ExperimentId) -> Dict[str, Any]:
        """Get formatted comparison data for dashboard."""
        comparison = self.evaluate_experiment(experiment_id)

        configs = [
            ("Single Agent, No Recovery", comparison.single_agent_no_recovery),
            ("Single Agent, With Recovery", comparison.single_agent_with_recovery),
            ("Multi Agent, No Recovery", comparison.multi_agent_no_recovery),
            ("Multi Agent, With Recovery", comparison.multi_agent_with_recovery)
        ]

        result = {}
        for name, metrics in configs:
            if metrics and metrics.total_runs > 0:
                result[name] = {
                    "total_runs": metrics.total_runs,
                    "task_success_rate": metrics.task_success_rate,
                    "failure_detection_rate": metrics.failure_detection_rate,
                    "recovery_success_rate": metrics.recovery_success_rate,
                    "mean_task_latency_ms": metrics.mean_task_latency_ms,
                    "std_task_latency_ms": metrics.std_task_latency_ms,
                    "mean_recovery_latency_ms": metrics.mean_recovery_latency_ms,
                    "mean_tool_calls": metrics.mean_tool_calls,
                    "mean_model_calls": metrics.mean_model_calls,
                    "mean_retry_count": metrics.mean_retry_count,
                    "false_recovery_rate": metrics.false_recovery_rate,
                    "unnecessary_retry_rate": metrics.unnecessary_retry_rate,
                    "verification_success_rate": metrics.verification_success_rate,
                    "graceful_failure_rate": metrics.graceful_failure_rate,
                    "mean_failure_propagation": metrics.mean_failure_propagation,
                    "confidence_interval": metrics.confidence_interval_95
                }

        return result