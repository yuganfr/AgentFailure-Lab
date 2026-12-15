"""Pre-defined task definitions for AgentFailure Lab experiments."""

from app.models import (
    TaskDefinition, TaskStep, TaskId,
    ArchitectureType, RecoveryMode
)
from app.tasks.simulated_tools import TOOL_REGISTRY
from typing import Dict, Any, List


def create_api_retrieval_storage_task() -> TaskDefinition:
    """Task: API data retrieval and database storage."""
    return TaskDefinition(
        task_id=TaskId(),
        name="api_retrieval_storage",
        description="Retrieve data from API and store in database",
        initial_state={"api_available": True, "db_connected": True},
        input_data={"api_endpoint": "/api/v1/items", "db_table": "items"},
        steps=[
            TaskStep(
                step_number=1,
                tool_name="api_data_retrieval",
                input_data={"endpoint": "/api/v1/items", "params": {}},
                expected_output={"data": [], "metadata": {}},
                validation_rules=["data_is_array", "count_gte_1"]
            ),
            TaskStep(
                step_number=2,
                tool_name="data_transformation",
                input_data={"data": "{{step_1_output.data}}", "operation": "validate"},
                expected_output={"result": [], "operation": "validate"},
                validation_rules=["all_valid"],
                depends_on=[1]
            ),
            TaskStep(
                step_number=3,
                tool_name="database_storage",
                input_data={"table": "items", "records": "{{step_2_output.result}}"},
                expected_output={"inserted_count": 3, "status": "success"},
                validation_rules=["inserted_count_eq_3"],
                depends_on=[2]
            ),
            TaskStep(
                step_number=4,
                tool_name="validation",
                input_data={"data": {"table": "items", "expected_count": 3}, "schema": {}},
                expected_output={"valid": True, "errors": []},
                validation_rules=["valid_true"],
                depends_on=[3]
            ),
        ],
        expected_final_output={"stored_count": 3, "validation_passed": True},
        ground_truth={"final_stored_count": 3, "all_steps_completed": True},
        failure_conditions=["api_unavailable", "db_connection_failed", "data_corruption"],
        available_tools=[
            TOOL_REGISTRY["api_data_retrieval"],
            TOOL_REGISTRY["database_storage"],
            TOOL_REGISTRY["data_transformation"],
            TOOL_REGISTRY["validation"],
        ],
        metadata={"category": "data_pipeline", "difficulty": "medium"}
    )


def create_multi_step_processing_task() -> TaskDefinition:
    """Task: Multi-step information processing."""
    return TaskDefinition(
        task_id=TaskId(),
        name="multi_step_processing",
        description="Process information through multiple transformation steps",
        initial_state={"pipeline_ready": True},
        input_data={"source_data": "raw_input"},
        steps=[
            TaskStep(
                step_number=1,
                tool_name="file_retrieval",
                input_data={"path": "/data/input.json", "format": "json"},
                expected_output={"content": {}, "format": "json"},
                validation_rules=["content_exists"]
            ),
            TaskStep(
                step_number=2,
                tool_name="data_transformation",
                input_data={"data": [{"value": "item_1"}, {"value": "item_2"}], "operation": "filter"},
                expected_output={"result": [], "operation": "filter"},
                validation_rules=["result_not_empty"],
                depends_on=[1]
            ),
            TaskStep(
                step_number=3,
                tool_name="data_transformation",
                input_data={"data": "{{step_2_output.result}}", "operation": "aggregate"},
                expected_output={"result": [], "operation": "aggregate"},
                validation_rules=["has_count"],
                depends_on=[2]
            ),
            TaskStep(
                step_number=4,
                tool_name="validation",
                input_data={"data": "{{step_3_output.result}}", "schema": {}},
                expected_output={"valid": True, "errors": []},
                validation_rules=["valid_true"],
                depends_on=[3]
            ),
        ],
        expected_final_output={"aggregated_count": 2, "validation_passed": True},
        ground_truth={"final_count": 2, "pipeline_complete": True},
        failure_conditions=["file_not_found", "transformation_error", "validation_failure"],
        available_tools=[
            TOOL_REGISTRY["file_retrieval"],
            TOOL_REGISTRY["data_transformation"],
            TOOL_REGISTRY["validation"],
        ],
        metadata={"category": "processing_pipeline", "difficulty": "medium"}
    )


def create_file_retrieval_validation_task() -> TaskDefinition:
    """Task: File retrieval and validation."""
    return TaskDefinition(
        task_id=TaskId(),
        name="file_retrieval_validation",
        description="Retrieve configuration file and validate its structure",
        initial_state={"file_system_accessible": True},
        input_data={"config_path": "/config/app.json"},
        steps=[
            TaskStep(
                step_number=1,
                tool_name="file_retrieval",
                input_data={"path": "/config/app.json", "format": "json"},
                expected_output={"content": {}, "path": "/config/app.json"},
                validation_rules=["has_config_object"]
            ),
            TaskStep(
                step_number=2,
                tool_name="validation",
                input_data={"data": "{{step_1_output.content}}", "schema": {"type": "object", "properties": {"version": {"type": "string"}, "settings": {"type": "object"}}}},
                expected_output={"valid": True, "errors": []},
                validation_rules=["valid_true"],
                depends_on=[1]
            ),
            TaskStep(
                step_number=3,
                tool_name="data_transformation",
                input_data={"data": [{"config": "{{step_1_output.content}}"}], "operation": "normalize"},
                expected_output={"result": [], "operation": "normalize"},
                validation_rules=["result_not_empty"],
                depends_on=[1]
            ),
        ],
        expected_final_output={"config_valid": True, "normalized": True},
        ground_truth={"config_version": "1.0", "settings_enabled": True},
        failure_conditions=["file_missing", "invalid_json", "schema_mismatch"],
        available_tools=[
            TOOL_REGISTRY["file_retrieval"],
            TOOL_REGISTRY["validation"],
            TOOL_REGISTRY["data_transformation"],
        ],
        metadata={"category": "config_validation", "difficulty": "easy"}
    )


def create_data_transformation_verification_task() -> TaskDefinition:
    """Task: Data transformation and verification."""
    return TaskDefinition(
        task_id=TaskId(),
        name="data_transformation_verification",
        description="Transform data through multiple operations and verify results",
        initial_state={"data_loaded": True},
        input_data={"dataset": "test_data"},
        steps=[
            TaskStep(
                step_number=1,
                tool_name="data_transformation",
                input_data={"data": [{"id": 1, "value": "a"}, {"id": 2, "value": "b"}, {"id": 3, "value": "c"}], "operation": "filter"},
                expected_output={"result": [], "operation": "filter"},
                validation_rules=["result_length_gte_1"]
            ),
            TaskStep(
                step_number=2,
                tool_name="data_transformation",
                input_data={"data": "{{step_1_output.result}}", "operation": "normalize"},
                expected_output={"result": [], "operation": "normalize"},
                validation_rules=["all_normalized"],
                depends_on=[1]
            ),
            TaskStep(
                step_number=3,
                tool_name="validation",
                input_data={"data": {"transformed": "{{step_2_output.result}}"}, "schema": {}},
                expected_output={"valid": True, "errors": []},
                validation_rules=["valid_true"],
                depends_on=[2]
            ),
        ],
        expected_final_output={"transformed_count": 3, "all_valid": True},
        ground_truth={"original_count": 3, "transformed_count": 3},
        failure_conditions=["transformation_failure", "verification_failure"],
        available_tools=[
            TOOL_REGISTRY["data_transformation"],
            TOOL_REGISTRY["validation"],
        ],
        metadata={"category": "data_transformation", "difficulty": "easy"}
    )


def create_multi_tool_workflow_task() -> TaskDefinition:
    """Task: Multi-tool workflow execution."""
    return TaskDefinition(
        task_id=TaskId(),
        name="multi_tool_workflow",
        description="Execute a complex workflow using multiple tools in sequence",
        initial_state={"workflow_engine": "ready", "all_services": "healthy"},
        input_data={"workflow_id": "wf_001", "payload": {"items": [1, 2, 3]}},
        steps=[
            TaskStep(
                step_number=1,
                tool_name="file_retrieval",
                input_data={"path": "/workflows/wf_001.json", "format": "json"},
                expected_output={"content": {}, "format": "json"},
                validation_rules=["has_workflow_def"]
            ),
            TaskStep(
                step_number=2,
                tool_name="api_data_retrieval",
                input_data={"endpoint": "/api/v1/external-data", "params": {"workflow": "wf_001"}},
                expected_output={"data": [], "metadata": {}},
                validation_rules=["data_retrieved"],
                depends_on=[1]
            ),
            TaskStep(
                step_number=3,
                tool_name="data_transformation",
                input_data={"data": "{{step_2_output.data}}", "operation": "validate"},
                expected_output={"result": [], "operation": "validate"},
                validation_rules=["all_valid"],
                depends_on=[2]
            ),
            TaskStep(
                step_number=4,
                tool_name="data_transformation",
                input_data={"data": "{{step_3_output.result}}", "operation": "aggregate"},
                expected_output={"result": [], "operation": "aggregate"},
                validation_rules=["aggregated"],
                depends_on=[3]
            ),
            TaskStep(
                step_number=5,
                tool_name="database_storage",
                input_data={"table": "workflow_results", "records": "{{step_4_output.result}}"},
                expected_output={"inserted_count": 1, "status": "success"},
                validation_rules=["stored_successfully"],
                depends_on=[4]
            ),
            TaskStep(
                step_number=6,
                tool_name="validation",
                input_data={"data": {"workflow": "wf_001", "completed": True}, "schema": {}},
                expected_output={"valid": True, "errors": []},
                validation_rules=["valid_true"],
                depends_on=[5]
            ),
        ],
        expected_final_output={"workflow_completed": True, "results_stored": 1},
        ground_truth={"workflow_id": "wf_001", "steps_executed": 6, "final_status": "completed"},
        failure_conditions=["api_failure", "db_failure", "transformation_error", "validation_error"],
        available_tools=[
            TOOL_REGISTRY["file_retrieval"],
            TOOL_REGISTRY["api_data_retrieval"],
            TOOL_REGISTRY["data_transformation"],
            TOOL_REGISTRY["database_storage"],
            TOOL_REGISTRY["validation"],
        ],
        metadata={"category": "complex_workflow", "difficulty": "hard"}
    )


# Registry of all available tasks
TASK_REGISTRY: Dict[str, TaskDefinition] = {
    "api_retrieval_storage": create_api_retrieval_storage_task(),
    "multi_step_processing": create_multi_step_processing_task(),
    "file_retrieval_validation": create_file_retrieval_validation_task(),
    "data_transformation_verification": create_data_transformation_verification_task(),
    "multi_tool_workflow": create_multi_tool_workflow_task(),
}


def get_task(name: str) -> TaskDefinition:
    """Get a task definition by name."""
    if name not in TASK_REGISTRY:
        raise ValueError(f"Task '{name}' not found. Available: {list(TASK_REGISTRY.keys())}")
    return TASK_REGISTRY[name]


def list_tasks() -> List[str]:
    """List all available task names."""
    return list(TASK_REGISTRY.keys())