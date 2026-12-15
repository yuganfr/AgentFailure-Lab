"""Multi-Agent Architecture Implementation."""

from typing import Dict, Any, List, Optional, Callable
from pydantic import BaseModel, Field
import time
from datetime import datetime
from copy import deepcopy
import uuid

from app.models import (
    AgentConfig, TaskDefinition, TaskStep, ExecutionEvent,
    ExecutionTrace, TaskStatus, ArchitectureType, RecoveryAction,
    RecoveryMode, ExperimentId, RunId, TaskId, AgentId, MultiAgentConfig
)
from app.tasks.simulated_tools import get_tool, TOOL_REGISTRY
from app.faults.fault_engine import FaultEngine
from app.recovery.recovery_engine import RecoveryEngine
from app.config import settings


class PlannerState(BaseModel):
    """State of the planner agent."""
    plan: List[Dict[str, Any]] = Field(default_factory=list)
    current_step_index: int = 0
    completed_steps: List[int] = Field(default_factory=list)
    failed_steps: List[int] = Field(default_factory=list)
    variables: Dict[str, Any] = Field(default_factory=dict)


class WorkerState(BaseModel):
    """State of a worker agent."""
    worker_id: str
    assigned_steps: List[int] = Field(default_factory=list)
    completed_steps: List[int] = Field(default_factory=list)
    failed_steps: List[int] = Field(default_factory=list)
    step_outputs: Dict[int, Dict[str, Any]] = Field(default_factory=dict)
    variables: Dict[str, Any] = Field(default_factory=dict)


class AggregatorState(BaseModel):
    """State of the aggregator agent."""
    verified_steps: List[int] = Field(default_factory=list)
    verification_results: Dict[int, bool] = Field(default_factory=dict)
    final_result: Optional[Dict[str, Any]] = None


class MultiAgent:
    """Multi-agent architecture with planner, workers, and aggregator."""

    def __init__(self, config: MultiAgentConfig, fault_engine: Optional[FaultEngine] = None):
        self.config = config
        self.fault_engine = fault_engine or FaultEngine(seed=config.planner.metadata.get("seed", 42))
        self.planner_recovery = RecoveryEngine(config.planner)
        self.worker_recovery_engines: Dict[str, RecoveryEngine] = {}
        self.aggregator_recovery = RecoveryEngine(config.aggregator)
        self.planner_state = PlannerState()
        self.worker_states: Dict[str, WorkerState] = {}
        self.aggregator_state = AggregatorState()
        self.trace: Optional[ExecutionTrace] = None
        self._tool_executor = self._default_tool_executor
        self._communication_overhead_ms = config.communication_overhead_ms
        self._initialize_workers()

    def _initialize_workers(self) -> None:
        """Initialize worker states and recovery engines."""
        for worker_config in self.config.workers:
            worker_id = worker_config.agent_id.value
            self.worker_states[worker_id] = WorkerState(worker_id=worker_id)
            self.worker_recovery_engines[worker_id] = RecoveryEngine(worker_config)

    def execute_task(self, task: TaskDefinition,
                     experiment_id: ExperimentId,
                     run_id: RunId) -> ExecutionTrace:
        """Execute a complete task using multi-agent architecture."""
        # Initialize trace
        self.trace = ExecutionTrace(
            experiment_id=experiment_id,
            run_id=run_id,
            task_id=task.task_id,
            architecture=ArchitectureType.MULTI_AGENT,
            started_at=datetime.utcnow(),
            final_status=TaskStatus.RUNNING
        )

        # Initialize states
        self.planner_state = PlannerState()
        self.planner_state.variables = deepcopy(task.initial_state)
        self.planner_state.variables.update(task.input_data)

        for worker_state in self.worker_states.values():
            worker_state.variables = deepcopy(task.initial_state)
            worker_state.variables.update(task.input_data)

        self.aggregator_state = AggregatorState()

        # Phase 1: Planning
        self._create_plan(task)

        # Phase 2: Execution (workers execute assigned steps)
        self._execute_plan(task)

        # Phase 3: Aggregation and verification
        self._aggregate_and_verify(task)

        # Finalize trace
        self.trace.completed_at = datetime.utcnow()
        self._finalize_trace(task)

        return self.trace

    def _create_plan(self, task: TaskDefinition) -> None:
        """Planner creates execution plan."""
        start_time = time.perf_counter()

        event = ExecutionEvent(
            experiment_id=self.trace.experiment_id,
            run_id=self.trace.run_id,
            task_id=self.trace.task_id,
            agent_id=self.config.planner.agent_id,
            architecture=ArchitectureType.MULTI_AGENT,
            step_number=0,
            tool_name="planning",
            input_data={"task": task.name, "steps": len(task.steps)},
            start_timestamp=datetime.utcnow()
        )

        # Simple deterministic planning: assign steps to workers round-robin
        plan = []
        worker_ids = [w.agent_id.value for w in self.config.workers]
        for i, step in enumerate(task.steps):
            worker_id = worker_ids[i % len(worker_ids)]
            plan.append({
                "step_number": step.step_number,
                "tool_name": step.tool_name,
                "input_data": step.input_data,
                "assigned_worker": worker_id,
                "depends_on": step.depends_on,
                "validation_rules": step.validation_rules
            })
            self.worker_states[worker_id].assigned_steps.append(step.step_number)

        self.planner_state.plan = plan

        event.end_timestamp = datetime.utcnow()
        event.latency_ms = (time.perf_counter() - start_time) * 1000 + self._communication_overhead_ms
        event.output_data = {"plan": plan}
        event.status = TaskStatus.SUCCESS
        self.trace.events.append(event)

    def _execute_plan(self, task: TaskDefinition) -> None:
        """Workers execute their assigned steps."""
        # Execute steps in dependency order
        completed_steps = set()
        step_map = {s.step_number: s for s in task.steps}
        plan_by_step = {p["step_number"]: p for p in self.planner_state.plan}

        # Sort steps by step number (they should already be in order)
        sorted_steps = sorted(task.steps, key=lambda s: s.step_number)

        for step in sorted_steps:
            plan_item = plan_by_step[step.step_number]
            worker_id = plan_item["assigned_worker"]
            worker_state = self.worker_states[worker_id]
            recovery_engine = self.worker_recovery_engines[worker_id]

            # Check dependencies
            deps_met = all(dep in completed_steps for dep in step.depends_on)
            if not deps_met:
                # Dependencies not met - fail this step
                worker_state.failed_steps.append(step.step_number)
                self.planner_state.failed_steps.append(step.step_number)
                continue

            # Execute step with fault injection and recovery
            success = self._execute_worker_step(
                worker_id, worker_state, recovery_engine, step, plan_item, completed_steps
            )

            if success:
                completed_steps.add(step.step_number)
                worker_state.completed_steps.append(step.step_number)
                self.planner_state.completed_steps.append(step.step_number)
            else:
                worker_state.failed_steps.append(step.step_number)
                self.planner_state.failed_steps.append(step.step_number)
                # Stop execution on failure if no recovery mode
                if self.config.planner.recovery_mode == RecoveryMode.NONE:
                    break

    def _execute_worker_step(self, worker_id: str, worker_state: WorkerState,
                             recovery_engine: RecoveryEngine, step: TaskStep,
                             plan_item: Dict[str, Any], completed_steps: set) -> bool:
        """Execute a single step by a worker."""
        start_time = time.perf_counter()

        # Prepare input with variable substitution
        input_data = self._substitute_variables(plan_item["input_data"], worker_state)

        # Create event
        event = ExecutionEvent(
            experiment_id=self.trace.experiment_id,
            run_id=self.trace.run_id,
            task_id=self.trace.task_id,
            agent_id=AgentId(value=worker_id),
            architecture=ArchitectureType.MULTI_AGENT,
            step_number=step.step_number,
            tool_name=step.tool_name,
            input_data=input_data,
            start_timestamp=datetime.utcnow()
        )

        # Execute tool
        tool_output = self._tool_executor(step.tool_name, input_data)

        # Add communication overhead
        time.sleep(self._communication_overhead_ms / 1000) if not settings.mock_mode else None

        event.end_timestamp = datetime.utcnow()
        event.latency_ms = (time.perf_counter() - start_time) * 1000 + self._communication_overhead_ms
        event.output_data = tool_output

        # Check for faults
        fault_category = None
        if self.fault_engine:
            fault = self.fault_engine.should_inject_fault(
                step.step_number, step.tool_name,
                {"step": step.step_number, "worker_id": worker_id}
            )
            if fault:
                event.fault_injected = fault
                fault_category = fault.category

        # Detect failure
        detected_fault = recovery_engine.detect_failure(tool_output, fault_category)
        if detected_fault:
            event.error_detected = detected_fault.value
            event.status = TaskStatus.FAILED

            # Attempt recovery
            if recovery_engine.should_attempt_recovery(detected_fault):
                recovery_result = recovery_engine.attempt_recovery(
                    tool_output, detected_fault,
                    step.tool_name, step.step_number,
                    lambda inp: self._tool_executor(step.tool_name, inp),
                    input_data
                )

                event.recovery_action = recovery_result.action_taken
                event.recovery_success = recovery_result.recovered

                if recovery_result.recovered:
                    event.status = TaskStatus.RECOVERED
                    event.output_data = recovery_result.output
                    tool_output = recovery_result.output
                else:
                    event.status = TaskStatus.FAILED
            else:
                event.status = TaskStatus.FAILED
        else:
            event.status = TaskStatus.SUCCESS

        # Store output
        worker_state.step_outputs[step.step_number] = tool_output
        self.trace.events.append(event)

        return event.status in [TaskStatus.SUCCESS, TaskStatus.RECOVERED]

    def _aggregate_and_verify(self, task: TaskDefinition) -> None:
        """Aggregator verifies results and produces final output."""
        start_time = time.perf_counter()

        event = ExecutionEvent(
            experiment_id=self.trace.experiment_id,
            run_id=self.trace.run_id,
            task_id=self.trace.task_id,
            agent_id=self.config.aggregator.agent_id,
            architecture=ArchitectureType.MULTI_AGENT,
            step_number=999,  # Special step for aggregation
            tool_name="aggregation",
            input_data={"task": task.name, "expected_output": task.expected_final_output},
            start_timestamp=datetime.utcnow()
        )

        # Collect all step outputs from workers
        all_outputs = {}
        for worker_state in self.worker_states.values():
            all_outputs.update(worker_state.step_outputs)

        # Verify against expected output
        verification_passed = self._verify_results(all_outputs, task.expected_final_output, task.ground_truth)
        self.aggregator_state.verification_results = {k: verification_passed for k in all_outputs.keys()}
        self.aggregator_state.verified_steps = list(all_outputs.keys()) if verification_passed else []
        self.aggregator_state.final_result = {
            "all_outputs": all_outputs,
            "verification_passed": verification_passed,
            "expected": task.expected_final_output,
            "ground_truth": task.ground_truth
        }

        event.end_timestamp = datetime.utcnow()
        event.latency_ms = (time.perf_counter() - start_time) * 1000 + self._communication_overhead_ms
        event.output_data = self.aggregator_state.final_result
        event.status = TaskStatus.SUCCESS if verification_passed else TaskStatus.FAILED
        self.trace.events.append(event)

    def _verify_results(self, outputs: Dict[int, Dict[str, Any]],
                        expected: Dict[str, Any], ground_truth: Dict[str, Any]) -> bool:
        """Verify results against expected output and ground truth."""
        # First, check if all steps have successful output
        all_success = all(o.get("success", False) for o in outputs.values())
        if not all_success:
            return False

        # Then verify specific expected outputs
        if "stored_count" in expected:
            # Find database storage output
            found = False
            for step_output in outputs.values():
                if step_output.get("data", {}).get("inserted_count") == expected["stored_count"]:
                    found = True
                    break
            if not found:
                return False
        if "aggregated_count" in expected:
            found = False
            for step_output in outputs.values():
                if step_output.get("data", {}).get("result"):
                    result = step_output["data"]["result"]
                    if isinstance(result, list) and len(result) > 0:
                        if result[0].get("count") == expected["aggregated_count"]:
                            found = True
                            break
            if not found:
                return False
        if "config_valid" in expected:
            found = False
            for step_output in outputs.values():
                if step_output.get("data", {}).get("valid") == expected["config_valid"]:
                    found = True
                    break
            if not found:
                return False
        if "transformed_count" in expected:
            found = False
            for step_output in outputs.values():
                if step_output.get("data", {}).get("result"):
                    if len(step_output["data"]["result"]) == expected["transformed_count"]:
                        found = True
                        break
            if not found:
                return False
        if "workflow_completed" in expected:
            found = False
            for step_output in outputs.values():
                if step_output.get("data", {}).get("status") == "success":
                    found = True
                    break
            if not found:
                return False

        return True

    def _finalize_trace(self, task: TaskDefinition) -> None:
        """Finalize the execution trace."""
        if self.aggregator_state.final_result and self.aggregator_state.final_result.get("verification_passed"):
            self.trace.final_status = TaskStatus.SUCCESS
        elif any(e.status == TaskStatus.FAILED for e in self.trace.events if e.step_number != 999):
            self.trace.final_status = TaskStatus.PARTIAL
        else:
            self.trace.final_status = TaskStatus.SUCCESS

        self.trace.total_latency_ms = sum(e.latency_ms for e in self.trace.events)
        self.trace.tool_calls = len([e for e in self.trace.events if e.step_number != 0 and e.step_number != 999])

        # Aggregate recovery stats
        total_attempts = self.planner_recovery.get_recovery_stats()["total_attempts"]
        successful = self.planner_recovery.get_recovery_stats()["successful_recoveries"]
        for engine in self.worker_recovery_engines.values():
            stats = engine.get_recovery_stats()
            total_attempts += stats["total_attempts"]
            successful += stats["successful_recoveries"]
        stats = self.aggregator_recovery.get_recovery_stats()
        total_attempts += stats["total_attempts"]
        successful += stats["successful_recoveries"]

        self.trace.recovery_attempts = total_attempts
        self.trace.successful_recoveries = successful

        # Aggregate token usage (mock for now)
        total_tokens = {"prompt": 0, "completion": 0, "total": 0}
        for event in self.trace.events:
            if event.token_usage:
                for key, value in event.token_usage.items():
                    total_tokens[key] = total_tokens.get(key, 0) + value
        self.trace.total_token_usage = total_tokens

    def _substitute_variables(self, input_data: Dict[str, Any], worker_state: WorkerState) -> Dict[str, Any]:
        """Substitute variables in input data."""
        result = deepcopy(input_data)

        def substitute_value(value: Any) -> Any:
            if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
                var_path = value[2:-2].strip()
                if var_path.startswith("step_") and "_output" in var_path:
                    parts = var_path.split("_output.")
                    step_num = int(parts[0].replace("step_", ""))
                    field_path = parts[1] if len(parts) > 1 else ""
                    step_output = worker_state.step_outputs.get(step_num, {})
                    if field_path:
                        current = step_output
                        for part in field_path.split("."):
                            if isinstance(current, dict):
                                current = current.get(part)
                            else:
                                return value
                        return current if current is not None else value
                    return step_output
                return worker_state.variables.get(var_path, value)
            elif isinstance(value, dict):
                return {k: substitute_value(v) for k, v in value.items()}
            elif isinstance(value, list):
                return [substitute_value(v) for v in value]
            return value

        return substitute_value(result)

    def _default_tool_executor(self, tool_name: str, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Default tool executor using simulated tools."""
        tool = get_tool(tool_name)
        if not tool:
            return {"success": False, "error": f"Tool '{tool_name}' not found", "error_code": "TOOL_NOT_FOUND"}

        # Check for fault injection
        fault_injection = None
        if self.fault_engine:
            # Fault injection is handled in _execute_worker_step
            pass

        return tool.execute(input_data, fault_injection)

    def get_execution_summary(self) -> Dict[str, Any]:
        """Get a summary of the execution."""
        if not self.trace:
            return {}

        worker_stats = {}
        for worker_id, engine in self.worker_recovery_engines.items():
            worker_stats[worker_id] = engine.get_recovery_stats()

        return {
            "trace_id": self.trace.trace_id,
            "task_id": self.trace.task_id.value,
            "architecture": self.trace.architecture.value,
            "final_status": self.trace.final_status.value,
            "total_steps": len([e for e in self.trace.events if e.step_number not in [0, 999]]),
            "planner_steps": 1,
            "aggregator_steps": 1,
            "worker_count": len(self.config.workers),
            "total_latency_ms": self.trace.total_latency_ms,
            "total_recovery_attempts": self.trace.recovery_attempts,
            "successful_recoveries": self.trace.successful_recoveries,
            "tool_calls": self.trace.tool_calls,
            "worker_recovery_stats": worker_stats,
            "verification_passed": self.aggregator_state.final_result.get("verification_passed", False) if self.aggregator_state.final_result else False
        }


def create_multi_agent(recovery_mode: str, num_workers: int = 2, seed: int = 42) -> MultiAgent:
    """Factory function to create a multi-agent system."""
    from app.models import RecoveryMode, ArchitectureType
    from app.recovery.recovery_engine import create_recovery_strategies

    recovery_mode_enum = RecoveryMode.NONE
    if recovery_mode == "basic":
        recovery_mode_enum = RecoveryMode.BASIC
    elif recovery_mode == "advanced":
        recovery_mode_enum = RecoveryMode.ADVANCED

    strategies = create_recovery_strategies(recovery_mode_enum)

    # Create planner
    planner = AgentConfig(
        agent_id=AgentId(),
        architecture=ArchitectureType.MULTI_AGENT,
        name=f"planner_{recovery_mode}",
        role="planner",
        recovery_mode=recovery_mode_enum,
        recovery_strategies=strategies,
        max_retries=3,
        timeout_seconds=30.0,
        metadata={"seed": seed}
    )

    # Create workers
    workers = []
    for i in range(num_workers):
        worker = AgentConfig(
            agent_id=AgentId(),
            architecture=ArchitectureType.MULTI_AGENT,
            name=f"worker_{i}_{recovery_mode}",
            role="worker",
            recovery_mode=recovery_mode_enum,
            recovery_strategies=strategies,
            max_retries=3,
            timeout_seconds=30.0,
            metadata={"seed": seed + i + 1}
        )
        workers.append(worker)

    # Create aggregator
    aggregator = AgentConfig(
        agent_id=AgentId(),
        architecture=ArchitectureType.MULTI_AGENT,
        name=f"aggregator_{recovery_mode}",
        role="aggregator",
        recovery_mode=recovery_mode_enum,
        recovery_strategies=strategies,
        max_retries=3,
        timeout_seconds=30.0,
        metadata={"seed": seed + num_workers + 1}
    )

    config = MultiAgentConfig(
        planner=planner,
        workers=workers,
        aggregator=aggregator,
        communication_overhead_ms=10.0
    )

    fault_engine = FaultEngine(seed=seed)
    return MultiAgent(config, fault_engine)