"""Recovery Engine for AgentFailure Lab."""

from typing import Dict, Any, List, Optional, Callable
from pydantic import BaseModel, Field
from enum import Enum
import time
from datetime import datetime
from copy import deepcopy

from app.models import (
    RecoveryAction, RecoveryMode, FaultCategory, FaultSeverity,
    ExecutionEvent, TaskStatus, AgentConfig, ArchitectureType
)
from app.config import settings


class RecoveryAttempt(BaseModel):
    """Record of a recovery attempt."""
    attempt_id: str = Field(default_factory=lambda: f"rec_{int(time.time() * 1000)}")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    fault_category: FaultCategory
    fault_severity: FaultSeverity
    recovery_action: RecoveryAction
    success: bool
    latency_ms: float
    details: Dict[str, Any] = Field(default_factory=dict)
    tool_name: str
    step_number: int


class RecoveryResult(BaseModel):
    """Result of a recovery attempt."""
    recovered: bool
    action_taken: RecoveryAction
    latency_ms: float
    output: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    attempts: List[RecoveryAttempt] = Field(default_factory=list)
    final_status: TaskStatus = TaskStatus.FAILED


class RecoveryStrategy(BaseModel):
    """Configuration for a recovery strategy."""
    action: RecoveryAction
    max_attempts: int = 3
    base_delay_ms: float = 100.0
    max_delay_ms: float = 5000.0
    exponential_base: float = 2.0
    conditions: List[str] = Field(default_factory=list)
    fallback: Optional[RecoveryAction] = None


class RecoveryEngine:
    """Manages failure detection and recovery for agents."""

    def __init__(self, agent_config: AgentConfig):
        self.agent_config = agent_config
        self.recovery_mode = agent_config.recovery_mode
        self.strategies = self._build_strategies()
        self.recovery_history: List[RecoveryAttempt] = []
        self.total_recovery_latency_ms = 0.0

    def _build_strategies(self) -> Dict[RecoveryAction, RecoveryStrategy]:
        """Build recovery strategies based on agent configuration."""
        strategies = {}

        if RecoveryAction.RETRY in self.agent_config.recovery_strategies:
            strategies[RecoveryAction.RETRY] = RecoveryStrategy(
                action=RecoveryAction.RETRY,
                max_attempts=self.agent_config.max_retries,
                base_delay_ms=100.0,
                conditions=["transient_error", "timeout", "http_500"]
            )

        if RecoveryAction.EXPONENTIAL_BACKOFF in self.agent_config.recovery_strategies:
            strategies[RecoveryAction.EXPONENTIAL_BACKOFF] = RecoveryStrategy(
                action=RecoveryAction.EXPONENTIAL_BACKOFF,
                max_attempts=self.agent_config.max_retries,
                base_delay_ms=200.0,
                max_delay_ms=10000.0,
                exponential_base=2.0,
                conditions=["rate_limit", "http_429", "timeout"]
            )

        if RecoveryAction.INPUT_VALIDATION in self.agent_config.recovery_strategies:
            strategies[RecoveryAction.INPUT_VALIDATION] = RecoveryStrategy(
                action=RecoveryAction.INPUT_VALIDATION,
                max_attempts=1,
                conditions=["missing_fields", "malformed_json", "incorrect_response"]
            )

        if RecoveryAction.ALTERNATIVE_TOOL in self.agent_config.recovery_strategies:
            strategies[RecoveryAction.ALTERNATIVE_TOOL] = RecoveryStrategy(
                action=RecoveryAction.ALTERNATIVE_TOOL,
                max_attempts=2,
                conditions=["tool_execution_failure", "api_unavailable"]
            )

        if RecoveryAction.REPLANNING in self.agent_config.recovery_strategies:
            strategies[RecoveryAction.REPLANNING] = RecoveryStrategy(
                action=RecoveryAction.REPLANNING,
                max_attempts=1,
                conditions=["contradictory_instructions", "partial_data", "stale_data"]
            )

        if RecoveryAction.RESULT_VERIFICATION in self.agent_config.recovery_strategies:
            strategies[RecoveryAction.RESULT_VERIFICATION] = RecoveryStrategy(
                action=RecoveryAction.RESULT_VERIFICATION,
                max_attempts=2,
                conditions=["silent_noop", "incorrect_response", "partial_data"]
            )

        if RecoveryAction.GRACEFUL_FAILURE in self.agent_config.recovery_strategies:
            strategies[RecoveryAction.GRACEFUL_FAILURE] = RecoveryStrategy(
                action=RecoveryAction.GRACEFUL_FAILURE,
                max_attempts=1,
                conditions=["critical_failure", "unrecoverable"]
            )

        return strategies

    def detect_failure(self, tool_output: Dict[str, Any], fault_category: Optional[FaultCategory] = None) -> Optional[FaultCategory]:
        """Detect if a tool output indicates a failure."""
        if tool_output.get("success") is False:
            error_code = tool_output.get("error_code", "").upper()
            error_map = {
                "API_UNAVAILABLE": FaultCategory.API_UNAVAILABLE,
                "HTTP_500": FaultCategory.HTTP_500,
                "HTTP_429": FaultCategory.HTTP_429,
                "TIMEOUT": FaultCategory.TIMEOUT,
                "MALFORMED_JSON": FaultCategory.MALFORMED_JSON,
                "TOOL_FAILURE": FaultCategory.TOOL_EXECUTION_FAILURE,
            }
            return error_map.get(error_code, FaultCategory.TOOL_EXECUTION_FAILURE)

        # Check for injected faults in successful responses
        fault_injected = tool_output.get("fault_injected")
        if fault_injected:
            try:
                return FaultCategory(fault_injected)
            except ValueError:
                pass

        # Check for silent failures
        if tool_output.get("success") is True:
            data = tool_output.get("data", {})
            if isinstance(data, dict):
                if data.get("noop") is True:
                    return FaultCategory.SILENT_NOOP
                if data.get("incorrect") is True:
                    return FaultCategory.INCORRECT_RESPONSE
                if data.get("contradiction") is True:
                    return FaultCategory.CONTRADICTORY_INSTRUCTIONS
                if data.get("_stale") is True:
                    return FaultCategory.STALE_DATA

        return fault_category

    def should_attempt_recovery(self, fault_category: FaultCategory) -> bool:
        """Determine if recovery should be attempted for this fault."""
        if self.recovery_mode == RecoveryMode.NONE:
            return False

        # Check if any strategy handles this fault
        for strategy in self.strategies.values():
            if fault_category.value in strategy.conditions:
                return True

        # Check generic conditions
        generic_conditions = ["transient_error", "timeout", "http_500", "rate_limit"]
        if fault_category.value in generic_conditions:
            return True

        return False

    def attempt_recovery(self, tool_output: Dict[str, Any], fault_category: FaultCategory,
                         tool_name: str, step_number: int,
                         execute_tool: Callable[[Dict[str, Any]], Dict[str, Any]],
                         original_input: Dict[str, Any]) -> RecoveryResult:
        """Attempt to recover from a failure."""
        start_time = time.perf_counter()
        attempts = []

        # Determine applicable strategies
        applicable_strategies = []
        for strategy in self.strategies.values():
            if fault_category.value in strategy.conditions:
                applicable_strategies.append(strategy)

        if not applicable_strategies:
            # Try graceful failure as last resort
            if RecoveryAction.GRACEFUL_FAILURE in self.strategies:
                applicable_strategies = [self.strategies[RecoveryAction.GRACEFUL_FAILURE]]

        if not applicable_strategies:
            return RecoveryResult(
                recovered=False,
                action_taken=RecoveryAction.GRACEFUL_FAILURE,
                latency_ms=(time.perf_counter() - start_time) * 1000,
                error="No applicable recovery strategy",
                final_status=TaskStatus.FAILED
            )

        # Try each strategy in order
        for strategy in applicable_strategies:
            for attempt_num in range(strategy.max_attempts):
                attempt_start = time.perf_counter()

                # Apply delay for retry/backoff strategies
                if strategy.action in [RecoveryAction.RETRY, RecoveryAction.EXPONENTIAL_BACKOFF]:
                    if attempt_num > 0:
                        delay = min(
                            strategy.base_delay_ms * (strategy.exponential_base ** (attempt_num - 1)),
                            strategy.max_delay_ms
                        )
                        if not settings.mock_mode:
                            time.sleep(delay / 1000)

                # Execute recovery action
                success, recovered_output = self._execute_recovery_action(
                    strategy.action,
                    tool_output,
                    fault_category,
                    tool_name,
                    step_number,
                    execute_tool,
                    original_input,
                    attempt_num
                )

                attempt_latency = (time.perf_counter() - attempt_start) * 1000
                attempt = RecoveryAttempt(
                    fault_category=fault_category,
                    fault_severity=FaultSeverity.MEDIUM,  # Would be passed in real implementation
                    recovery_action=strategy.action,
                    success=success,
                    latency_ms=attempt_latency,
                    tool_name=tool_name,
                    step_number=step_number,
                    details={"attempt_number": attempt_num + 1}
                )
                attempts.append(attempt)
                self.recovery_history.append(attempt)
                self.total_recovery_latency_ms += attempt_latency

                if success:
                    return RecoveryResult(
                        recovered=True,
                        action_taken=strategy.action,
                        latency_ms=(time.perf_counter() - start_time) * 1000,
                        output=recovered_output,
                        attempts=attempts,
                        final_status=TaskStatus.RECOVERED
                    )

                # Check fallback
                if strategy.fallback and strategy.fallback in self.strategies:
                    # Try fallback strategy next
                    pass

        return RecoveryResult(
            recovered=False,
            action_taken=applicable_strategies[-1].action,
            latency_ms=(time.perf_counter() - start_time) * 1000,
            attempts=attempts,
            error="All recovery strategies exhausted",
            final_status=TaskStatus.FAILED
        )

    def _execute_recovery_action(self, action: RecoveryAction,
                                 tool_output: Dict[str, Any],
                                 fault_category: FaultCategory,
                                 tool_name: str,
                                 step_number: int,
                                 execute_tool: Callable,
                                 original_input: Dict[str, Any],
                                 attempt_num: int) -> tuple[bool, Optional[Dict[str, Any]]]:
        """Execute a specific recovery action."""

        if action == RecoveryAction.RETRY:
            # Simply retry the same tool with same input
            result = execute_tool(original_input)
            return result.get("success", False), result

        elif action == RecoveryAction.EXPONENTIAL_BACKOFF:
            # Retry with backoff (delay already applied)
            result = execute_tool(original_input)
            return result.get("success", False), result

        elif action == RecoveryAction.INPUT_VALIDATION:
            # Validate and potentially fix input
            validated_input = self._validate_and_fix_input(original_input, tool_output)
            if validated_input != original_input:
                result = execute_tool(validated_input)
                return result.get("success", False), result
            return False, None

        elif action == RecoveryAction.ALTERNATIVE_TOOL:
            # Try alternative tool (simplified - would need tool mapping)
            # For now, just retry with modified input
            modified_input = deepcopy(original_input)
            modified_input["_recovery_attempt"] = attempt_num + 1
            result = execute_tool(modified_input)
            return result.get("success", False), result

        elif action == RecoveryAction.REPLANNING:
            # Replan - modify approach (simplified)
            modified_input = deepcopy(original_input)
            modified_input["_replan"] = True
            modified_input["_attempt"] = attempt_num + 1
            result = execute_tool(modified_input)
            return result.get("success", False), result

        elif action == RecoveryAction.RESULT_VERIFICATION:
            # Verify result and potentially re-execute
            if self._verify_result(tool_output):
                return True, tool_output
            # Re-execute
            result = execute_tool(original_input)
            return result.get("success", False), result

        elif action == RecoveryAction.GRACEFUL_FAILURE:
            # Report failure gracefully
            return False, {
                "success": False,
                "error": "Graceful failure after recovery attempts",
                "recovery_attempts": len(self.recovery_history),
                "final_status": "failed_gracefully"
            }

        return False, None

    def _validate_and_fix_input(self, input_data: Dict[str, Any], tool_output: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and attempt to fix input data."""
        fixed = deepcopy(input_data)
        # Add validation fixes based on fault type
        fault_injected = tool_output.get("fault_injected", "")
        if "missing_fields" in fault_injected:
            # Add missing required fields with defaults
            fixed["_validated"] = True
        elif "malformed_json" in fault_injected:
            fixed["_json_repaired"] = True
        return fixed

    def _verify_result(self, tool_output: Dict[str, Any]) -> bool:
        """Verify if a tool result is valid."""
        if not tool_output.get("success"):
            return False
        data = tool_output.get("data", {})
        if isinstance(data, dict):
            # Check for silent failures
            if data.get("noop") or data.get("incorrect") or data.get("contradiction"):
                return False
        return True

    def get_recovery_stats(self) -> Dict[str, Any]:
        """Get recovery statistics."""
        if not self.recovery_history:
            return {
                "total_attempts": 0,
                "successful_recoveries": 0,
                "total_recovery_latency_ms": 0.0,
                "actions_used": {}
            }

        successful = sum(1 for a in self.recovery_history if a.success)
        actions_used = {}
        for attempt in self.recovery_history:
            action = attempt.recovery_action.value
            actions_used[action] = actions_used.get(action, 0) + 1

        return {
            "total_attempts": len(self.recovery_history),
            "successful_recoveries": successful,
            "total_recovery_latency_ms": self.total_recovery_latency_ms,
            "actions_used": actions_used,
            "recovery_rate": successful / len(self.recovery_history) if self.recovery_history else 0.0
        }

    def reset(self) -> None:
        """Reset recovery engine state."""
        self.recovery_history = []
        self.total_recovery_latency_ms = 0.0


def create_recovery_strategies(recovery_mode: RecoveryMode) -> List[RecoveryAction]:
    """Create default recovery strategies based on mode."""
    if recovery_mode == RecoveryMode.NONE:
        return []
    elif recovery_mode == RecoveryMode.BASIC:
        return [
            RecoveryAction.RETRY,
            RecoveryAction.EXPONENTIAL_BACKOFF,
            RecoveryAction.GRACEFUL_FAILURE
        ]
    elif recovery_mode == RecoveryMode.ADVANCED:
        return [
            RecoveryAction.RETRY,
            RecoveryAction.EXPONENTIAL_BACKOFF,
            RecoveryAction.INPUT_VALIDATION,
            RecoveryAction.ALTERNATIVE_TOOL,
            RecoveryAction.REPLANNING,
            RecoveryAction.RESULT_VERIFICATION,
            RecoveryAction.GRACEFUL_FAILURE
        ]
    return []