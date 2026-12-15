"""Single Agent Architecture Implementation."""

from typing import Dict, Any, List, Optional, Callable
from pydantic import BaseModel, Field
import time
from datetime import datetime
from copy import deepcopy

from app.models import (
    AgentConfig, TaskDefinition, TaskStep, ExecutionEvent,
    ExecutionTrace, TaskStatus, ArchitectureType, RecoveryAction,
    ExperimentId, RunId, TaskId, AgentId
)
from app.tasks.simulated_tools import get_tool, TOOL_REGISTRY
from app.faults.fault_engine import FaultEngine, FaultInjectionResult
from app.recovery.recovery_engine import RecoveryEngine, RecoveryResult
from app.config import settings


class SingleAgentState(BaseModel):
    """State of a single agent during execution."""
    current_step: int = 0
    step_outputs: Dict[int, Dict[str, Any]] = Field(default_factory=dict)
    variables: Dict[str, Any] = Field(default_factory=dict)
    completed_steps: List[int] = Field(default_factory=list)
    failed_steps: List[int] = Field(default_factory=list)


class SingleAgent:
    """Single agent that executes tasks sequentially with optional recovery."""

    def __init__(self, config: AgentConfig, fault_engine: Optional[FaultEngine] = None):
        self.config = config
        self.fault_engine = fault_engine or FaultEngine(seed=config.metadata.get("seed", 42))
        self.recovery_engine = RecoveryEngine(config)
        self.state = SingleAgentState()
        self.trace: Optional[ExecutionTrace] = None
        self._tool_executor = self._default_tool_executor

    def _default_tool_executor(self, tool_name: str, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Default tool executor using simulated tools."""
        tool = get_tool(tool_name)
        if not tool:
            return {"success": False, "error": f"Tool '{tool_name}' not found", "error_code": "TOOL_NOT_FOUND"}

        # Check for fault injection
        fault_injection = None
        if self.fault_engine:
            fault = self.fault_engine.should_inject_fault(
                self.state.current_step + 1,
                tool_name,
                {"step": self.state.current_step, "agent_id": self.config.agent_id.value}
            )
            if fault:
                fault_injection = {
                    "category": fault.category.value,
                    "severity": fault.severity.value,
                    **fault.trigger_conditions
                }

        result = tool.execute(input_data, fault_injection)

        # Apply fault injection if triggered
        if fault_injection and self.fault_engine:
            fault = self.fault_engine.should_inject_fault(
                self.state.current_step + 1,
                tool_name,
                {"step": self.state.current_step, "agent_id": self.config.agent_id.value}
            )
            if fault:
                injection_result = self.fault_engine.inject_fault(
                    result, fault, self.state.current_step + 1, tool_name,
                    {"step": self.state.current_step, "agent_id": self.config.agent_id.value}
                )
                if injection_result.injected and injection_result.modified_output:
                    result = injection_result.modified_output

        return result

    def execute_task(self, task: TaskDefinition,
                     experiment_id: ExperimentId,
                     run_id: RunId) -> ExecutionTrace:
        """Execute a complete task and return the execution trace."""
        # Initialize trace
        self.trace = ExecutionTrace(
            experiment_id=experiment_id,
            run_id=run_id,
            task_id=task.task_id,
            architecture=ArchitectureType.SINGLE_AGENT,
            started_at=datetime.utcnow(),
            final_status=TaskStatus.RUNNING
        )

        # Initialize state
        self.state = SingleAgentState()
        self.state.variables = deepcopy(task.initial_state)
        self.state.variables.update(task.input_data)

        # Execute steps in order
        for step in task.steps:
            self.state.current_step = step.step_number
            success = self._execute_step(step, task)

            if not success:
                # Check if we should continue or fail
                if self.config.recovery_mode == "none":
                    self.trace.final_status = TaskStatus.FAILED
                    break
                # With recovery, we might have recovered and continued
                if self.trace.events and self.trace.events[-1].status == TaskStatus.FAILED:
                    self.trace.final_status = TaskStatus.FAILED
                    break

        # Finalize trace
        self.trace.completed_at = datetime.utcnow()
        if self.trace.final_status == TaskStatus.RUNNING:
            # Check if all steps completed successfully
            all_success = all(e.status == TaskStatus.SUCCESS for e in self.trace.events)
            self.trace.final_status = TaskStatus.SUCCESS if all_success else TaskStatus.PARTIAL

        self.trace.total_latency_ms = sum(e.latency_ms for e in self.trace.events)
        self.trace.tool_calls = len(self.trace.events)
        self.trace.recovery_attempts = self.recovery_engine.get_recovery_stats()["total_attempts"]
        self.trace.successful_recoveries = self.recovery_engine.get_recovery_stats()["successful_recoveries"]

        # Aggregate token usage
        total_tokens = {"prompt": 0, "completion": 0, "total": 0}
        for event in self.trace.events:
            if event.token_usage:
                for key, value in event.token_usage.items():
                    total_tokens[key] = total_tokens.get(key, 0) + value
        self.trace.total_token_usage = total_tokens

        return self.trace

    def _execute_step(self, step: TaskStep, task: TaskDefinition) -> bool:
        """Execute a single step with fault injection and recovery."""
        start_time = time.perf_counter()

        # Prepare input with variable substitution
        input_data = self._substitute_variables(step.input_data)

        # Create initial event
        event = ExecutionEvent(
            experiment_id=self.trace.experiment_id,
            run_id=self.trace.run_id,
            task_id=self.trace.task_id,
            agent_id=self.config.agent_id,
            architecture=ArchitectureType.SINGLE_AGENT,
            step_number=step.step_number,
            tool_name=step.tool_name,
            input_data=input_data,
            start_timestamp=datetime.utcnow()
        )

        # Execute tool
        tool_output = self._tool_executor(step.tool_name, input_data)

        # Record basic timing
        event.end_timestamp = datetime.utcnow()
        event.latency_ms = (time.perf_counter() - start_time) * 1000
        event.output_data = tool_output

        # Check for faults
        fault_category = None
        if self.fault_engine:
            fault = self.fault_engine.should_inject_fault(
                step.step_number, step.tool_name,
                {"step": step.step_number, "agent_id": self.config.agent_id.value}
            )
            if fault:
                event.fault_injected = fault
                fault_category = fault.category

        # Detect failure
        detected_fault = self.recovery_engine.detect_failure(tool_output, fault_category)
        if detected_fault:
            event.error_detected = detected_fault.value
            event.status = TaskStatus.FAILED

            # Attempt recovery if enabled
            if self.recovery_engine.should_attempt_recovery(detected_fault):
                recovery_result = self.recovery_engine.attempt_recovery(
                    tool_output, detected_fault,
                    step.tool_name, step.step_number,
                    lambda inp: self._tool_executor(step.tool_name, inp),
                    input_data
                )

                event.recovery_action = recovery_result.action_taken
                event.recovery_success = recovery_result.recovered
                self.trace.recovery_attempts += len(recovery_result.attempts)
                self.trace.successful_recoveries += sum(1 for a in recovery_result.attempts if a.success)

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

        # Store step output for variable substitution
        self.state.step_outputs[step.step_number] = tool_output
        if event.status in [TaskStatus.SUCCESS, TaskStatus.RECOVERED]:
            self.state.completed_steps.append(step.step_number)
        else:
            self.state.failed_steps.append(step.step_number)

        # Add event to trace
        self.trace.events.append(event)

        # Return whether step succeeded (including recovery)
        return event.status in [TaskStatus.SUCCESS, TaskStatus.RECOVERED]

    def _substitute_variables(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Substitute variables in input data."""
        result = deepcopy(input_data)

        def substitute_value(value: Any) -> Any:
            if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
                var_path = value[2:-2].strip()
                # Handle step_X_output.field format
                if var_path.startswith("step_") and "_output" in var_path:
                    parts = var_path.split("_output.")
                    step_num = int(parts[0].replace("step_", ""))
                    field_path = parts[1] if len(parts) > 1 else ""
                    step_output = self.state.step_outputs.get(step_num, {})
                    if field_path:
                        # Navigate nested path
                        current = step_output
                        for part in field_path.split("."):
                            if isinstance(current, dict):
                                current = current.get(part)
                            else:
                                return value
                        return current if current is not None else value
                    return step_output
                # Handle direct variable lookup
                return self.state.variables.get(var_path, value)
            elif isinstance(value, dict):
                return {k: substitute_value(v) for k, v in value.items()}
            elif isinstance(value, list):
                return [substitute_value(v) for v in value]
            return value

        return substitute_value(result)

    def get_execution_summary(self) -> Dict[str, Any]:
        """Get a summary of the execution."""
        if not self.trace:
            return {}

        return {
            "trace_id": self.trace.trace_id,
            "task_id": self.trace.task_id.value,
            "architecture": self.trace.architecture.value,
            "final_status": self.trace.final_status.value,
            "total_steps": len(self.trace.events),
            "successful_steps": sum(1 for e in self.trace.events if e.status == TaskStatus.SUCCESS),
            "recovered_steps": sum(1 for e in self.trace.events if e.status == TaskStatus.RECOVERED),
            "failed_steps": sum(1 for e in self.trace.events if e.status == TaskStatus.FAILED),
            "total_latency_ms": self.trace.total_latency_ms,
            "total_recovery_attempts": self.trace.recovery_attempts,
            "successful_recoveries": self.trace.successful_recoveries,
            "tool_calls": self.trace.tool_calls,
            "recovery_stats": self.recovery_engine.get_recovery_stats()
        }


def create_single_agent(architecture: str, recovery_mode: str, seed: int = 42) -> SingleAgent:
    """Factory function to create a single agent."""
    from app.models import RecoveryMode

    recovery_mode_enum = RecoveryMode.NONE
    if recovery_mode == "basic":
        recovery_mode_enum = RecoveryMode.BASIC
    elif recovery_mode == "advanced":
        recovery_mode_enum = RecoveryMode.ADVANCED

    strategies = []
    if recovery_mode_enum != RecoveryMode.NONE:
        from app.recovery.recovery_engine import create_recovery_strategies
        strategies = create_recovery_strategies(recovery_mode_enum)

    config = AgentConfig(
        agent_id=AgentId(),
        architecture=ArchitectureType.SINGLE_AGENT,
        name=f"single_agent_{recovery_mode}",
        role="single",
        recovery_mode=recovery_mode_enum,
        recovery_strategies=strategies,
        max_retries=3,
        timeout_seconds=30.0,
        metadata={"seed": seed}
    )

    fault_engine = FaultEngine(seed=seed)
    return SingleAgent(config, fault_engine)