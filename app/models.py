"""Core data models for AgentFailure Lab."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from enum import Enum
import uuid


class ArchitectureType(str, Enum):
    """Agent architecture types."""
    SINGLE_AGENT = "single_agent"
    MULTI_AGENT = "multi_agent"


class RecoveryMode(str, Enum):
    """Recovery mode for agents."""
    NONE = "none"
    BASIC = "basic"
    ADVANCED = "advanced"


class FaultCategory(str, Enum):
    """Categories of faults that can be injected."""
    API_UNAVAILABLE = "api_unavailable"
    HTTP_500 = "http_500"
    HTTP_429 = "http_429"
    TIMEOUT = "timeout"
    MISSING_FIELDS = "missing_fields"
    MALFORMED_JSON = "malformed_json"
    PARTIAL_DATA = "partial_data"
    STALE_DATA = "stale_data"
    INCORRECT_RESPONSE = "incorrect_response"
    TOOL_EXECUTION_FAILURE = "tool_execution_failure"
    CONTRADICTORY_INSTRUCTIONS = "contradictory_instructions"
    SILENT_NOOP = "silent_noop"


class FaultSeverity(str, Enum):
    """Severity levels for faults."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TaskStatus(str, Enum):
    """Task execution status."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    RECOVERED = "recovered"
    PARTIAL = "partial"


class RecoveryAction(str, Enum):
    """Types of recovery actions."""
    RETRY = "retry"
    EXPONENTIAL_BACKOFF = "exponential_backoff"
    INPUT_VALIDATION = "input_validation"
    ALTERNATIVE_TOOL = "alternative_tool"
    REPLANNING = "replanning"
    RESULT_VERIFICATION = "result_verification"
    GRACEFUL_FAILURE = "graceful_failure"


class ExperimentStatus(str, Enum):
    """Experiment execution status."""
    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# Core identifiers
class ExperimentId(BaseModel):
    value: str = Field(default_factory=lambda: str(uuid.uuid4()))


class RunId(BaseModel):
    value: str = Field(default_factory=lambda: str(uuid.uuid4()))


class TaskId(BaseModel):
    value: str = Field(default_factory=lambda: str(uuid.uuid4()))


class AgentId(BaseModel):
    value: str = Field(default_factory=lambda: str(uuid.uuid4()))


class FaultId(BaseModel):
    value: str = Field(default_factory=lambda: str(uuid.uuid4()))


# Fault Configuration
class FaultConfig(BaseModel):
    """Configuration for a single fault injection."""
    fault_id: FaultId = Field(default_factory=FaultId)
    category: FaultCategory
    severity: FaultSeverity = FaultSeverity.MEDIUM
    target_tool: str
    target_stage: Optional[str] = None
    trigger_conditions: Dict[str, Any] = Field(default_factory=dict)
    probability: float = Field(default=1.0, ge=0.0, le=1.0)
    duration: Optional[int] = Field(default=None, description="Duration in steps")
    persistence: bool = Field(default=False)
    expected_recovery: Optional[RecoveryAction] = None
    seed: Optional[int] = None

    def should_trigger(self, step: int, context: Dict[str, Any]) -> bool:
        """Deterministically determine if fault should trigger."""
        if self.seed is not None:
            import random
            rng = random.Random(self.seed + step)
            return rng.random() < self.probability
        return True


# Task Definitions
class ToolDefinition(BaseModel):
    """Definition of a simulated tool."""
    name: str
    description: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    deterministic: bool = True
    mock_output: Optional[Any] = None


class TaskStep(BaseModel):
    """A single step in a task."""
    step_number: int
    tool_name: str
    input_data: Dict[str, Any]
    expected_output: Optional[Dict[str, Any]] = None
    validation_rules: List[str] = Field(default_factory=list)
    depends_on: List[int] = Field(default_factory=list)


class TaskDefinition(BaseModel):
    """Complete task definition with ground truth."""
    task_id: TaskId = Field(default_factory=TaskId)
    name: str
    description: str
    initial_state: Dict[str, Any] = Field(default_factory=dict)
    input_data: Dict[str, Any] = Field(default_factory=dict)
    steps: List[TaskStep]
    expected_final_output: Dict[str, Any]
    ground_truth: Dict[str, Any]
    failure_conditions: List[str] = Field(default_factory=list)
    available_tools: List[ToolDefinition] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


# Agent Definitions
class AgentConfig(BaseModel):
    """Configuration for an agent."""
    agent_id: AgentId = Field(default_factory=AgentId)
    architecture: ArchitectureType
    name: str
    role: str  # planner, worker, aggregator, single
    recovery_mode: RecoveryMode = RecoveryMode.NONE
    recovery_strategies: List[RecoveryAction] = Field(default_factory=list)
    max_retries: int = 3
    timeout_seconds: float = 30.0
    llm_config: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class MultiAgentConfig(BaseModel):
    """Configuration for multi-agent architecture."""
    planner: AgentConfig
    workers: List[AgentConfig]
    aggregator: AgentConfig
    communication_overhead_ms: float = 10.0


# Execution Trace
class ExecutionEvent(BaseModel):
    """Single execution event in a trace."""
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    experiment_id: ExperimentId
    run_id: RunId
    task_id: TaskId
    agent_id: AgentId
    architecture: ArchitectureType
    step_number: int
    tool_name: str
    input_data: Dict[str, Any]
    output_data: Optional[Dict[str, Any]] = None
    start_timestamp: datetime = Field(default_factory=datetime.utcnow)
    end_timestamp: Optional[datetime] = None
    latency_ms: float = 0.0
    fault_injected: Optional[FaultConfig] = None
    error_detected: Optional[str] = None
    recovery_action: Optional[RecoveryAction] = None
    recovery_success: Optional[bool] = None
    token_usage: Optional[Dict[str, int]] = None
    model_identifier: Optional[str] = None
    status: TaskStatus = TaskStatus.RUNNING
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ExecutionTrace(BaseModel):
    """Complete execution trace for a run."""
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    experiment_id: ExperimentId
    run_id: RunId
    task_id: TaskId
    architecture: ArchitectureType
    events: List[ExecutionEvent] = Field(default_factory=list)
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    final_status: TaskStatus = TaskStatus.PENDING
    total_latency_ms: float = 0.0
    total_token_usage: Dict[str, int] = Field(default_factory=dict)
    recovery_attempts: int = 0
    successful_recoveries: int = 0
    tool_calls: int = 0
    model_calls: int = 0


# Experiment Configuration
class ExperimentConfig(BaseModel):
    """Complete experiment configuration."""
    experiment_id: ExperimentId = Field(default_factory=ExperimentId)
    name: str
    description: str
    task_definitions: List[TaskDefinition]
    agent_configs: List[AgentConfig]
    multi_agent_configs: List[MultiAgentConfig] = Field(default_factory=list)
    fault_configs: List[FaultConfig] = Field(default_factory=list)
    repetitions: int = 5
    random_seed: int = 42
    max_concurrent_runs: int = 1
    timeout_seconds: int = 300
    mock_mode: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ExperimentRun(BaseModel):
    """Single experiment run record."""
    run_id: RunId = Field(default_factory=RunId)
    experiment_id: ExperimentId
    task_id: TaskId
    agent_config: AgentConfig
    fault_config: Optional[FaultConfig] = None
    trace: Optional[ExecutionTrace] = None
    status: ExperimentStatus = ExperimentStatus.CREATED
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None


# Evaluation Metrics
class RunMetrics(BaseModel):
    """Metrics for a single run."""
    run_id: RunId
    task_id: TaskId
    architecture: ArchitectureType
    recovery_mode: RecoveryMode
    fault_category: Optional[FaultCategory] = None
    task_success: bool = False
    failure_detected: bool = False
    failure_detected_count: int = 0
    injected_failure_count: int = 0
    recovery_attempted: bool = False
    recovery_successful: bool = False
    recovery_latency_ms: float = 0.0
    task_latency_ms: float = 0.0
    token_usage: Dict[str, int] = Field(default_factory=dict)
    tool_calls: int = 0
    model_calls: int = 0
    retry_count: int = 0
    false_recovery_count: int = 0
    unnecessary_retry_count: int = 0
    verification_success: bool = False
    graceful_failure: bool = False
    failure_propagation_count: int = 0


class AggregatedMetrics(BaseModel):
    """Aggregated metrics across multiple runs."""
    experiment_id: ExperimentId
    architecture: ArchitectureType
    recovery_mode: RecoveryMode
    fault_category: Optional[FaultCategory] = None
    total_runs: int = 0
    successful_runs: int = 0
    task_success_rate: float = 0.0
    failure_detection_rate: float = 0.0
    recovery_success_rate: float = 0.0
    mean_recovery_latency_ms: float = 0.0
    mean_task_latency_ms: float = 0.0
    std_task_latency_ms: float = 0.0
    total_token_usage: Dict[str, int] = Field(default_factory=dict)
    mean_tool_calls: float = 0.0
    mean_model_calls: float = 0.0
    mean_retry_count: float = 0.0
    false_recovery_rate: float = 0.0
    unnecessary_retry_rate: float = 0.0
    verification_success_rate: float = 0.0
    graceful_failure_rate: float = 0.0
    mean_failure_propagation: float = 0.0
    confidence_interval_95: Optional[Dict[str, float]] = None


class ComparisonResult(BaseModel):
    """Comparison between architectures."""
    experiment_id: ExperimentId
    single_agent_no_recovery: Optional[AggregatedMetrics] = None
    single_agent_with_recovery: Optional[AggregatedMetrics] = None
    multi_agent_no_recovery: Optional[AggregatedMetrics] = None
    multi_agent_with_recovery: Optional[AggregatedMetrics] = None
    statistical_significance: Dict[str, Any] = Field(default_factory=dict)