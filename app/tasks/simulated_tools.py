"""Simulated tools for deterministic task execution."""

from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
import json
import random
import time
from datetime import datetime

from app.models import ToolDefinition


class SimulatedTool(ToolDefinition):
    """Base class for simulated tools - extends ToolDefinition with execution logic."""
    seed: Optional[int] = None
    failure_modes: Dict[str, Any] = Field(default_factory=dict)

    def execute(self, input_data: Dict[str, Any], fault_injection: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Execute the tool with optional fault injection."""
        start_time = time.perf_counter()

        # Apply fault injection if provided
        if fault_injection:
            return self._apply_fault(input_data, fault_injection)

        # Normal execution
        result = self._execute_normal(input_data)

        latency_ms = (time.perf_counter() - start_time) * 1000
        return {
            "success": True,
            "data": result,
            "latency_ms": latency_ms,
            "tool_name": self.name
        }

    def _execute_normal(self, input_data: Dict[str, Any]) -> Any:
        """Normal deterministic execution."""
        if self.mock_output is not None:
            return self.mock_output
        return {"status": "ok", "input_received": input_data}

    def _apply_fault(self, input_data: Dict[str, Any], fault: Dict[str, Any]) -> Dict[str, Any]:
        """Apply fault injection to the tool execution."""
        fault_type = fault.get("category", "unknown")
        severity = fault.get("severity", "medium")

        if fault_type == "api_unavailable":
            return {"success": False, "error": "API unavailable", "error_code": "API_UNAVAILABLE", "latency_ms": 0}
        elif fault_type == "http_500":
            return {"success": False, "error": "Internal server error", "error_code": "HTTP_500", "latency_ms": 100}
        elif fault_type == "http_429":
            return {"success": False, "error": "Rate limited", "error_code": "HTTP_429", "retry_after": fault.get("retry_after", 60), "latency_ms": 50}
        elif fault_type == "timeout":
            time.sleep(fault.get("duration", 5) / 1000)  # Simulate timeout
            return {"success": False, "error": "Request timeout", "error_code": "TIMEOUT", "latency_ms": fault.get("duration", 5000)}
        elif fault_type == "missing_fields":
            result = self._execute_normal(input_data)
            if isinstance(result, dict) and fault.get("fields_to_remove"):
                for field in fault["fields_to_remove"]:
                    result.pop(field, None)
            return {"success": True, "data": result, "latency_ms": 10, "fault_applied": "missing_fields"}
        elif fault_type == "malformed_json":
            return {"success": False, "error": "Malformed JSON response", "error_code": "MALFORMED_JSON", "latency_ms": 10}
        elif fault_type == "partial_data":
            result = self._execute_normal(input_data)
            if isinstance(result, dict):
                # Return only partial data
                keys = list(result.keys())
                keep_count = max(1, len(keys) // 2)
                partial = {k: result[k] for k in keys[:keep_count]}
                return {"success": True, "data": partial, "latency_ms": 10, "fault_applied": "partial_data"}
            return {"success": True, "data": result, "latency_ms": 10}
        elif fault_type == "stale_data":
            result = self._execute_normal(input_data)
            if isinstance(result, dict):
                result["_stale"] = True
                result["_timestamp"] = "2020-01-01T00:00:00Z"
            return {"success": True, "data": result, "latency_ms": 10, "fault_applied": "stale_data"}
        elif fault_type == "incorrect_response":
            return {"success": True, "data": {"incorrect": True, "wrong_data": "This is wrong"}, "latency_ms": 10, "fault_applied": "incorrect_response"}
        elif fault_type == "tool_execution_failure":
            return {"success": False, "error": "Tool execution failed", "error_code": "TOOL_FAILURE", "latency_ms": 100}
        elif fault_type == "contradictory_instructions":
            return {"success": True, "data": {"contradiction": True, "message": "Conflicting instructions detected"}, "latency_ms": 10, "fault_applied": "contradictory_instructions"}
        elif fault_type == "silent_noop":
            return {"success": True, "data": {"noop": True, "message": "Operation completed (no-op)"}, "latency_ms": 5, "fault_applied": "silent_noop"}

        return {"success": False, "error": f"Unknown fault type: {fault_type}", "latency_ms": 0}


# Pre-defined simulated tools for common tasks
class APIDataRetrievalTool(SimulatedTool):
    """Simulated API data retrieval tool."""
    name: str = "api_data_retrieval"
    description: str = "Retrieve data from an external API"
    input_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "endpoint": {"type": "string"},
            "params": {"type": "object"}
        },
        "required": ["endpoint"]
    }
    output_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "data": {"type": "array"},
            "metadata": {"type": "object"}
        }
    }

    def _execute_normal(self, input_data: Dict[str, Any]) -> Any:
        endpoint = input_data.get("endpoint", "")
        return {
            "data": [
                {"id": 1, "value": "item_1", "timestamp": "2024-01-01T10:00:00Z"},
                {"id": 2, "value": "item_2", "timestamp": "2024-01-01T10:01:00Z"},
                {"id": 3, "value": "item_3", "timestamp": "2024-01-01T10:02:00Z"}
            ],
            "metadata": {"endpoint": endpoint, "count": 3, "retrieved_at": datetime.utcnow().isoformat()}
        }


class DatabaseStorageTool(SimulatedTool):
    """Simulated database storage tool."""
    name: str = "database_storage"
    description: str = "Store data in a database"
    input_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "table": {"type": "string"},
            "records": {"type": "array"}
        },
        "required": ["table", "records"]
    }
    output_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "inserted_count": {"type": "integer"},
            "status": {"type": "string"}
        }
    }

    def _execute_normal(self, input_data: Dict[str, Any]) -> Any:
        records = input_data.get("records", [])
        return {
            "inserted_count": len(records),
            "status": "success",
            "table": input_data.get("table", "default")
        }


class DataTransformationTool(SimulatedTool):
    """Simulated data transformation tool."""
    name: str = "data_transformation"
    description: str = "Transform and process data"
    input_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "data": {"type": "array"},
            "operation": {"type": "string", "enum": ["filter", "aggregate", "validate", "normalize"]}
        },
        "required": ["data", "operation"]
    }
    output_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "result": {"type": "array"},
            "operation": {"type": "string"},
            "stats": {"type": "object"}
        }
    }

    def _execute_normal(self, input_data: Dict[str, Any]) -> Any:
        data = input_data.get("data", [])
        operation = input_data.get("operation", "filter")

        if operation == "filter":
            result = [d for d in data if d.get("value", "").startswith("item")]
        elif operation == "aggregate":
            result = [{"count": len(data), "items": [d.get("value") for d in data]}]
        elif operation == "validate":
            result = [{"valid": True, "item": d} for d in data]
        elif operation == "normalize":
            result = [{"normalized": d.get("value", "").upper()} for d in data]
        else:
            result = data

        return {
            "result": result,
            "operation": operation,
            "stats": {"input_count": len(data), "output_count": len(result)}
        }


class FileRetrievalTool(SimulatedTool):
    """Simulated file retrieval tool."""
    name: str = "file_retrieval"
    description: str = "Retrieve and read file contents"
    input_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "format": {"type": "string", "enum": ["json", "text", "csv"]}
        },
        "required": ["path"]
    }
    output_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "content": {"type": "object"},
            "path": {"type": "string"},
            "format": {"type": "string"}
        }
    }

    def _execute_normal(self, input_data: Dict[str, Any]) -> Any:
        return {
            "content": {"config": {"version": "1.0", "settings": {"enabled": True}}},
            "path": input_data.get("path", "/config/app.json"),
            "format": input_data.get("format", "json")
        }


class ValidationTool(SimulatedTool):
    """Simulated validation tool."""
    name: str = "validation"
    description: str = "Validate data against schema"
    input_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "data": {"type": "object"},
            "schema": {"type": "object"}
        },
        "required": ["data", "schema"]
    }
    output_schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "valid": {"type": "boolean"},
            "errors": {"type": "array"}
        }
    }

    def _execute_normal(self, input_data: Dict[str, Any]) -> Any:
        return {
            "valid": True,
            "errors": [],
            "validated_at": datetime.utcnow().isoformat()
        }


# Tool registry
TOOL_REGISTRY: Dict[str, SimulatedTool] = {
    "api_data_retrieval": APIDataRetrievalTool(),
    "database_storage": DatabaseStorageTool(),
    "data_transformation": DataTransformationTool(),
    "file_retrieval": FileRetrievalTool(),
    "validation": ValidationTool(),
}


def get_tool(name: str) -> Optional[SimulatedTool]:
    """Get a tool by name."""
    return TOOL_REGISTRY.get(name)


def register_tool(tool: SimulatedTool) -> None:
    """Register a new tool."""
    TOOL_REGISTRY[tool.name] = tool