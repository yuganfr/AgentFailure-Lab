# AgentFailure Lab - Development Log

## Project Overview
**Project Name:** AgentFailure Lab
**Type:** Open-source autonomous AI agent reliability testing framework
**Research Question:** "Can a lightweight, standardized fault-injection and recovery-analysis framework improve the reliability of autonomous AI agents while maintaining an acceptable computational overhead?"

## Development Timeline

### Phase 1: Environment and Foundation (Completed)
- Created project structure with modular architecture
- Set up Python 3.11+ environment with dependencies (pydantic, sqlalchemy, streamlit, plotly, pytest)
- Configured environment variables (.env) for NVIDIA NIM integration
- Created core data models (models.py) for all domain entities
- Implemented configuration management (config.py)

### Phase 2: Core Architecture (Completed)
- **Task Environment** (tasks/):
  - Simulated tools: API data retrieval, database storage, data transformation, file retrieval, validation
  - 5 pre-defined multi-step tasks with ground truth validation
  - Deterministic execution with variable substitution

- **Agent Execution Engine** (agents/):
  - Single-agent architecture with sequential step execution
  - Multi-agent architecture (planner, 2 workers, aggregator) with communication overhead
  - Both support configurable recovery modes (none, basic, advanced)

- **Fault Injection Engine** (faults/):
  - 12 fault categories: api_unavailable, http_500, http_429, timeout, missing_fields, malformed_json, partial_data, stale_data, incorrect_response, tool_execution_failure, contradictory_instructions, silent_noop
  - Deterministic seeding for reproducibility
  - Configurable probability, duration, persistence, severity

- **Recovery Engine** (recovery/):
  - 7 recovery strategies: retry, exponential_backoff, input_validation, alternative_tool, replanning, result_verification, graceful_failure
  - Per-agent configurable strategy selection
  - Recovery statistics tracking

### Phase 3: Storage and Evaluation (Completed)
- **SQLite Storage** (storage/):
  - SQLAlchemy models for experiments, runs, metrics, fault logs, recovery logs
  - Repository pattern for data access
  - Automatic schema initialization

- **Evaluation Engine** (evaluation/):
  - Run-level metrics: task success, failure detection, recovery success, latency, token usage, tool calls
  - Aggregated metrics with confidence intervals
  - Four-configuration comparison: single/multi agent × with/without recovery

### Phase 4: Experiment Manager (Completed)
- **Experiment Manager** (experiments/):
  - Configurable experiment creation with tasks, agents, faults, repetitions
  - Automatic run configuration generation for all combinations
  - Progress tracking and callback support
  - Database persistence of all results

### Phase 5: Integration Testing (Completed)
- Comprehensive integration test suite (14 tests passing)
- Tests for all four experimental configurations:
  - Single-agent without recovery
  - Single-agent with recovery
  - Multi-agent without recovery
  - Multi-agent with recovery
- Verified deterministic reproducibility with fixed seeds
- Verified mock mode operation (no API calls)

### Phase 6: Streamlit Dashboard (Completed)
- **9 Interactive Pages:**
  1. Overview - Experiment summary and key metrics
  2. Create Experiment - Configuration wizard
  3. Run Experiments - Execution with progress tracking
  4. Agent Comparison - Side-by-side architecture comparison
  5. Fault Analysis - Fault injection and recovery analysis
  6. Execution Traces - Detailed step-by-step inspection
  7. Reliability Metrics - Consistency, failure propagation, pass-k analysis
  8. Cost & Latency - Token usage, computational overhead, cost estimation
  9. Research Results - Statistical tests, effect sizes, confidence intervals

## Key Technical Decisions

### 1. SimulatedTool Inherits from ToolDefinition
- Fixed Pydantic validation error by making SimulatedTool extend ToolDefinition
- Preserves execution logic while maintaining schema compatibility
- Single source of truth for tool definitions

### 2. Deterministic Fault Injection
- Uses seeded random generators for reproducible fault injection
- Tracks injection counts per step to prevent re-injection on retries
- Supports both isolated and compound faults

### 3. Recovery Tracking
- Records every recovery attempt with latency and outcome
- Distinguishes between failure detection, recovery attempt, and recovery success
- Tracks false recovery and unnecessary retry rates

### 4. Mock Mode by Default
- All experiments run in mock mode without external API calls
- NVIDIA NIM integration is optional and configurable
- Centralized rate limiter ready for production use

### 5. Database-First Design
- All results persisted to SQLite via SQLAlchemy
- Supports experiment resumption and historical comparison
- Repository pattern for clean data access

## Demo Experiment Results

**Configuration:** api_retrieval_storage task, 3 fault types (http_500, timeout, missing_fields), 3 repetitions

| Configuration | Success Rate | Failure Detection | Recovery Success | Avg Latency |
|--------------|--------------|-------------------|------------------|-------------|
| Single, No Recovery | 25.0% | 100% | 0% | 1.4 ms |
| Single, With Recovery | 25.0% | 100% | 66.7% | 1.4 ms |
| Multi, No Recovery | 25.0% | 100% | 0% | 37.6 ms |
| Multi, With Recovery | **75.0%** | 100% | 66.7% | 52.6 ms |

**Key Findings:**
- Multi-agent with recovery significantly outperforms other configurations (75% vs 25%)
- Recovery mechanisms achieve 66.7% recovery success rate
- Multi-agent architecture has higher latency due to communication overhead
- False recovery rate is 50% for single-agent with recovery (needs investigation)

## Known Issues and Limitations

1. **Mock Mode Only:** Real LLM integration not yet tested
2. **Limited Fault Combinations:** Compound fault scenarios need expansion
3. **Single Task Type:** Demo uses only api_retrieval_storage task
4. **Statistical Power:** Only 3 repetitions limits significance testing
5. **Windows Path Handling:** Some path operations may need cross-platform testing
6. **DateTime Deprecation:** Using datetime.utcnow() (scheduled for removal in Python 3.14+)

## Next Steps (Remaining Tasks)

1. **NVIDIA NIM Integration:**
   - Implement rate-limited LLM client
   - Add token budget enforcement
   - Test with real model calls

2. **Additional Tasks:**
   - Expand task library with more complex scenarios
   - Add AppWorld-style interactive environments
   - Implement τ-bench compatible tasks

3. **Advanced Recovery:**
   - LLM-based replanning
   - Semantic error diagnosis
   - Cross-agent recovery coordination

4. **Dashboard Enhancements:**
   - Real-time experiment monitoring
   - Export to PDF/LaTeX for papers
   - Comparative experiment view

5. **Documentation:**
   - API reference
   - User guide
   - Research methodology documentation

## Files Created/Modified

### Core Application
- `app/config.py` - Configuration management
- `app/models.py` - All domain models
- `app/tasks/simulated_tools.py` - Simulated tool implementations
- `app/tasks/task_definitions.py` - 5 pre-defined tasks
- `app/faults/fault_engine.py` - Fault injection engine
- `app/recovery/recovery_engine.py` - Recovery strategies
- `app/agents/single_agent.py` - Single-agent architecture
- `app/agents/multi_agent.py` - Multi-agent architecture
- `app/storage/database.py` - SQLite storage with SQLAlchemy
- `app/evaluation/metrics.py` - Metrics calculation and evaluation
- `app/experiments/manager.py` - Experiment orchestration

### Dashboard
- `app/dashboard/main.py` - Main Streamlit app
- `app/dashboard/pages/1_Overview.py` - Overview page
- `app/dashboard/pages/2_Create_Experiment.py` - Experiment creation
- `app/dashboard/pages/3_Run_Experiments.py` - Experiment execution
- `app/dashboard/pages/4_Agent_Comparison.py` - Architecture comparison
- `app/dashboard/pages/5_Fault_Analysis.py` - Fault analysis
- `app/dashboard/pages/6_Execution_Traces.py` - Trace inspection
- `app/dashboard/pages/7_Reliability_Metrics.py` - Reliability metrics
- `app/dashboard/pages/8_Cost_Latency_Analysis.py` - Cost/latency analysis
- `app/dashboard/pages/9_Research_Results.py` - Research results

### Tests
- `tests/integration/test_experiment_integration.py` - 14 integration tests

### Configuration
- `requirements.txt` - Python dependencies
- `.env` - Environment configuration
- `.env.example` - Environment template
- `.gitignore` - Git ignore rules
- `pytest.ini` - Pytest configuration

### Scripts
- `scripts/run_demo.py` - Demo experiment runner

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run integration tests
python -m pytest tests/integration/test_experiment_integration.py -v

# Run demo experiment
python scripts/run_demo.py

# Start dashboard
streamlit run app/dashboard/main.py
```

## Research Compliance

- All experiments use fixed random seeds for reproducibility
- No fabricated results - all metrics computed from actual execution traces
- Clear distinction between mock/simulated and real LLM results
- Statistical tests include confidence intervals and effect sizes
- Rate limiting infrastructure ready for production API usage