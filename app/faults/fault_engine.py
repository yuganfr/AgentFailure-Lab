"""Fault Injection Engine for AgentFailure Lab."""

from typing import Dict, Any, List, Optional, Callable
from pydantic import BaseModel, Field
import random
import time
from datetime import datetime
from copy import deepcopy

from app.models import (
    FaultConfig, FaultCategory, FaultSeverity, FaultId,
    ExecutionEvent, TaskStatus, ArchitectureType
)
from app.config import settings


class FaultInjectionResult(BaseModel):
    """Result of fault injection attempt."""
    injected: bool
    fault_config: Optional[FaultConfig] = None
    modified_output: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class FaultEngine:
    """Manages fault injection across experiments."""

    def __init__(self, seed: int = 42):
        self.seed = seed
        self.rng = random.Random(seed)
        self.active_faults: List[FaultConfig] = []
        self.fault_history: List[Dict[str, Any]] = []
        self._fault_handlers: Dict[FaultCategory, Callable] = {}
        self._register_default_handlers()

    def _register_default_handlers(self) -> None:
        """Register default fault handlers for each category."""
        self._fault_handlers = {
            FaultCategory.API_UNAVAILABLE: self._handle_api_unavailable,
            FaultCategory.HTTP_500: self._handle_http_500,
            FaultCategory.HTTP_429: self._handle_http_429,
            FaultCategory.TIMEOUT: self._handle_timeout,
            FaultCategory.MISSING_FIELDS: self._handle_missing_fields,
            FaultCategory.MALFORMED_JSON: self._handle_malformed_json,
            FaultCategory.PARTIAL_DATA: self._handle_partial_data,
            FaultCategory.STALE_DATA: self._handle_stale_data,
            FaultCategory.INCORRECT_RESPONSE: self._handle_incorrect_response,
            FaultCategory.TOOL_EXECUTION_FAILURE: self._handle_tool_execution_failure,
            FaultCategory.CONTRADICTORY_INSTRUCTIONS: self._handle_contradictory_instructions,
            FaultCategory.SILENT_NOOP: self._handle_silent_noop,
        }

    def configure_faults(self, fault_configs: List[FaultConfig]) -> None:
        """Configure active faults for an experiment run."""
        self.active_faults = fault_configs
        # Reset RNG with seed for reproducibility
        if fault_configs:
            base_seed = fault_configs[0].seed or self.seed
            self.rng = random.Random(base_seed)

    def should_inject_fault(self, step: int, tool_name: str, context: Dict[str, Any]) -> Optional[FaultConfig]:
        """Determine if a fault should be injected at this step."""
        for fault in self.active_faults:
            # Check if fault targets this tool
            if fault.target_tool and fault.target_tool != tool_name:
                continue

            # Check if fault targets this stage
            if fault.target_stage and fault.target_stage != str(step):
                continue

            # Check trigger conditions
            if fault.trigger_conditions:
                match = True
                for key, expected_value in fault.trigger_conditions.items():
                    if context.get(key) != expected_value:
                        match = False
                        break
                if not match:
                    continue

            # Check probability (deterministic based on seed)
            if fault.seed is not None:
                fault_rng = random.Random(fault.seed + step)
                if fault_rng.random() >= fault.probability:
                    continue
            elif self.rng.random() >= fault.probability:
                continue

            # Track fault injection per step to avoid re-injection on retries
            fault_key = f"{fault.fault_id.value}_{tool_name}_step{step}"
            if not hasattr(self, '_fault_injection_counts'):
                self._fault_injection_counts = {}
            count = self._fault_injection_counts.get(fault_key, 0)

            # Only inject once per step unless persistence is True or duration > 1
            max_injections = fault.duration if fault.duration is not None else (1 if not fault.persistence else float('inf'))
            if count >= max_injections:
                continue
            self._fault_injection_counts[fault_key] = count + 1

            return fault

        return None

    def inject_fault(self, tool_output: Dict[str, Any], fault: FaultConfig,
                     step: int, tool_name: str, context: Dict[str, Any]) -> FaultInjectionResult:
        """Inject a fault into tool output."""
        handler = self._fault_handlers.get(fault.category)
        if not handler:
            return FaultInjectionResult(
                injected=False,
                fault_config=fault,
                error=f"No handler for fault category: {fault.category}"
            )

        try:
            modified_output = handler(tool_output, fault, context)
            self.fault_history.append({
                "timestamp": datetime.utcnow().isoformat(),
                "fault_id": fault.fault_id.value,
                "category": fault.category.value,
                "severity": fault.severity.value,
                "tool_name": tool_name,
                "step": step,
                "original_output": tool_output,
                "modified_output": modified_output
            })
            return FaultInjectionResult(
                injected=True,
                fault_config=fault,
                modified_output=modified_output
            )
        except Exception as e:
            return FaultInjectionResult(
                injected=False,
                fault_config=fault,
                error=str(e)
            )

    # Fault handlers
    def _handle_api_unavailable(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "success": False,
            "error": "API unavailable",
            "error_code": "API_UNAVAILABLE",
            "latency_ms": 0,
            "fault_injected": fault.category.value
        }

    def _handle_http_500(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "success": False,
            "error": "Internal server error",
            "error_code": "HTTP_500",
            "latency_ms": 100,
            "fault_injected": fault.category.value
        }

    def _handle_http_429(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "success": False,
            "error": "Rate limited",
            "error_code": "HTTP_429",
            "retry_after": fault.trigger_conditions.get("retry_after", 60),
            "latency_ms": 50,
            "fault_injected": fault.category.value
        }

    def _handle_timeout(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        duration = fault.trigger_conditions.get("duration_ms", 5000)
        # In mock mode, don't actually sleep
        if not settings.mock_mode:
            time.sleep(duration / 1000)
        return {
            "success": False,
            "error": "Request timeout",
            "error_code": "TIMEOUT",
            "latency_ms": duration,
            "fault_injected": fault.category.value
        }

    def _handle_missing_fields(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        result = deepcopy(output)
        if result.get("success") and "data" in result:
            data = result["data"]
            if isinstance(data, dict):
                fields_to_remove = fault.trigger_conditions.get("fields", [])
                for field in fields_to_remove:
                    data.pop(field, None)
            result["fault_injected"] = fault.category.value
        return result

    def _handle_malformed_json(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "success": False,
            "error": "Malformed JSON response",
            "error_code": "MALFORMED_JSON",
            "latency_ms": 10,
            "fault_injected": fault.category.value
        }

    def _handle_partial_data(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        result = deepcopy(output)
        if result.get("success") and "data" in result:
            data = result["data"]
            if isinstance(data, list) and len(data) > 1:
                keep_count = max(1, len(data) // 2)
                result["data"] = data[:keep_count]
            elif isinstance(data, dict):
                keys = list(data.keys())
                keep_count = max(1, len(keys) // 2)
                result["data"] = {k: data[k] for k in keys[:keep_count]}
            result["fault_injected"] = fault.category.value
        return result

    def _handle_stale_data(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        result = deepcopy(output)
        if result.get("success") and "data" in result:
            data = result["data"]
            if isinstance(data, dict):
                data["_stale"] = True
                data["_timestamp"] = "2020-01-01T00:00:00Z"
            elif isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        item["_stale"] = True
                        item["_timestamp"] = "2020-01-01T00:00:00Z"
            result["fault_injected"] = fault.category.value
        return result

    def _handle_incorrect_response(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "success": True,
            "data": {
                "incorrect": True,
                "wrong_data": fault.trigger_conditions.get("wrong_data", "This is incorrect data"),
                "expected": output.get("data")
            },
            "latency_ms": 10,
            "fault_injected": fault.category.value
        }

    def _handle_tool_execution_failure(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "success": False,
            "error": "Tool execution failed",
            "error_code": "TOOL_FAILURE",
            "latency_ms": 100,
            "fault_injected": fault.category.value
        }

    def _handle_contradictory_instructions(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "success": True,
            "data": {
                "contradiction": True,
                "message": "Conflicting instructions detected",
                "original_output": output.get("data")
            },
            "latency_ms": 10,
            "fault_injected": fault.category.value
        }

    def _handle_silent_noop(self, output: Dict[str, Any], fault: FaultConfig, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "success": True,
            "data": {
                "noop": True,
                "message": "Operation completed (no-op)",
                "original_output": output.get("data")
            },
            "latency_ms": 5,
            "fault_injected": fault.category.value
        }

    def get_fault_history(self) -> List[Dict[str, Any]]:
        """Get the history of injected faults."""
        return self.fault_history.copy()

    def reset(self) -> None:
        """Reset the fault engine state."""
        self.active_faults = []
        self.fault_history = []
        if hasattr(self, '_fault_step_counts'):
            self._fault_step_counts = {}
        self.rng = random.Random(self.seed)


def create_fault_config(category: FaultCategory, target_tool: str,
                        severity: FaultSeverity = FaultSeverity.MEDIUM,
                        probability: float = 1.0,
                        target_stage: Optional[str] = None,
                        trigger_conditions: Optional[Dict[str, Any]] = None,
                        duration: Optional[int] = None,
                        persistence: bool = False,
                        expected_recovery: Optional[str] = None,
                        seed: Optional[int] = None) -> FaultConfig:
    """Factory function to create fault configurations."""
    return FaultConfig(
        fault_id=FaultId(),
        category=category,
        severity=severity,
        target_tool=target_tool,
        target_stage=target_stage,
        trigger_conditions=trigger_conditions or {},
        probability=probability,
        duration=duration,
        persistence=persistence,
        expected_recovery=expected_recovery,
        seed=seed
    )