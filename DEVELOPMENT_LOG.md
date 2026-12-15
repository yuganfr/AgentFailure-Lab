# AgentFailure Lab - Development Log

## Project Overview
**Project Name:** AgentFailure Lab
**Type:** Experimental Python project for AI agent reliability testing
**Core Question:** Does adding recovery mechanisms make AI agents more reliable, and what does that reliability cost?

---

## Development Timeline

### Phase 1: Environment and Foundation (Completed)
- Created project structure with modular architecture
- Set up Python 3.11+ environment with dependencies (pydantic, sqlalchemy, streamlit, plotly, pytest)
- Configured environment variables (.env) for optional NVIDIA NIM integration
- Created core data models (models.py) for all domain entities
- Implemented configuration management (config.py)

### Phase 2: Core Architecture (Completed)

**Task Environment** (tasks/):
- Simulated tools: API data retrieval, database storage, data transformation, file retrieval, validation
- 5 pre-defined multi-step tasks with ground truth validation
- Deterministic execution with variable substitution

**Agent Execution Engine** (agents/):
- Single-agent architecture with sequential step execution
- Multi-agent architecture (planner, 2 workers, aggregator) with communication overhead
- Both support configurable recovery modes (none, basic, advanced)

**Fault Injection Engine** (faults/):
- 11 fault categories implemented: api_unavailable, http_500, http_429, timeout, missing_fields, malformed_json, partial_data, stale_data, incorrect_response, tool_execution_failure, contradictory_instructions, silent_noop
  - Note: Earlier documentation claimed 12; actual count is 11
- Deterministic seeding for reproducibility
- Configurable probability, duration, persistence, severity

**Recovery Engine** (recovery/):
- 7 recovery strategies: retry, exponential_backoff, input_validation, alternative_tool, replanning, result_verification, graceful_failure
- Per-agent configurable strategy selection
- Recovery statistics tracking

### Phase 3: Storage and Evaluation (Completed)

**SQLite Storage** (storage/):
- SQLAlchemy models for experiments, runs, metrics, fault logs, recovery logs
- Repository pattern for data access
- Automatic schema initialization

**Evaluation Engine** (evaluation/):
- Run-level metrics: task success, failure detection, recovery success, latency, token usage, tool calls
- Aggregated metrics with confidence intervals (Wilson score interval for binomial proportions)
- Four-configuration comparison: single/multi agent × with/without recovery

### Phase 4: Experiment Manager (Completed)

**Experiment Manager** (experiments/):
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
- 9 Interactive Pages:
  1. Overview - Experiment summary and key metrics
  2. Create Experiment - Configuration wizard
  3. Run Experiments - Execution with progress tracking
  4. Agent Comparison - Side-by-side architecture comparison
  5. Fault Analysis - Fault injection and recovery analysis
  6. Execution Traces - Detailed step-by-step inspection
  7. Reliability Metrics - Consistency, failure propagation, pass-k analysis
  8. Cost & Latency - Token usage, computational overhead, cost estimation
  9. Research Results - Statistical tests, effect sizes, confidence intervals

---

## Key Technical Decisions

### 1. SimulatedTool Inherits from ToolDefinition
- Fixed Pydantic validation error by making SimulatedTool extend ToolDefinition
- Preserves execution logic while maintaining schema compatibility
- Single source of truth for tool definitions

### 2. Deterministic Fault Injection
- Uses seeded random generators for reproducible fault injection
- Tracks injection counts per step to prevent re-injection on retries
- Supports both isolated and compound faults (though compound not fully explored)

### 3. Recovery Tracking
- Records every recovery attempt with latency and outcome
- Distinguishes between failure detection, recovery attempt, and recovery success
- Tracks false recovery and unnecessary retry rates

### 4. Mock Mode by Default
- All experiments run in mock mode without external API calls
- NVIDIA NIM integration is optional and configurable
- Centralized rate limiter ready for production use (not yet tested with real API)

### 5. Database-First Design
- All results persisted to SQLite via SQLAlchemy
- Supports experiment resumption and historical comparison
- Repository pattern for clean data access

---

## Demo Experiment Results

**Configuration:** api_retrieval_storage task, 3 fault types (http_500, timeout, missing_fields), 3 repetitions per configuration

| Configuration | Success Rate | Failure Detection | Recovery Success | Avg Latency |
|--------------|--------------|-------------------|------------------|-------------|
| Single, No Recovery | 25.0% | 100% | 0% | 1.4 ms |
| Single, With Recovery | 25.0% | 100% | 66.7% | 1.4 ms |
| Multi, No Recovery | 25.0% | 100% | 0% | 37.6 ms |
| Multi, With Recovery | **75.0%** | 100% | 66.7% | 52.6 ms |

**Observations (not conclusions):**
- Multi-agent with recovery shows higher success rate in this specific task/fault combination
- Recovery mechanisms achieve ~67% recovery success rate
- Multi-agent architecture has higher latency due to communication overhead
- False recovery rate is 50% for single-agent with recovery (needs investigation)
- Small sample size (n=3 per config) limits statistical confidence

---

## Known Issues and Limitations (Honest Assessment)

1. **Mock Mode Only**: Real LLM integration not yet tested; NVIDIA NIM client exists but untested
2. **Limited Fault Combinations**: Compound fault scenarios (multiple simultaneous failures) not implemented
3. **Single Task Type for Demo**: Demo uses only api_retrieval_storage task; 4 other tasks exist but unvalidated
4. **Statistical Power**: Default 3–5 repetitions insufficient for significance testing; need power analysis
5. **Controlled Variables**: Current 2×2 design doesn't control for tool calls, model selection, or execution budget across architectures
6. **Windows Path Handling**: Some path operations need cross-platform testing
7. **DateTime Deprecation**: Using datetime.utcnow() (scheduled for removal in Python 3.14+)
8. **Artifact File**: Root-level file `D:proojectappdashboardpages__init__.py` needs removal from git history
9. **Env File**: `.env.production` committed accidentally; should be in .gitignore only

---

## What Failed / Changed During Development

| Issue | What Happened | Resolution |
|-------|---------------|------------|
| Pydantic v2 validation errors | SimulatedTool didn't match ToolDefinition schema | Made SimulatedTool extend ToolDefinition |
| Datetime JSON serialization | trace.model_dump() doesn't serialize datetime by default | Changed to trace.model_dump(mode='json') |
| Streamlit import errors | Pages couldn't import from app.* | Added project root to sys.path in main.py |
| ExperimentId type mismatch | Dashboard passed string, evaluator expected ExperimentId | Wrap strings in ExperimentId(value=...) |
| Missing scipy dependency | research_results.py uses scipy.stats | Added to requirements.txt |
| Git history pollution | .env.production and artifact file committed | Removed from index, added to .gitignore |

---

## Next Steps (Prioritized)

### Immediate (Clean up)
- [ ] Remove `D:proojectappdashboardpages__init__.py` from git history completely
- [ ] Remove `.env.production` from git history completely
- [ ] Update .gitignore to prevent re-committing
- [ ] Fix datetime.utcnow() deprecation warnings

### Short-term (Validation)
- [ ] Test NVIDIA NIM integration with real API calls
- [ ] Run pilot experiments to estimate variance for power analysis
- [ ] Add cost per successful task metric (C_s = Total Cost / Successful Tasks)
- [ ] Implement compound fault injection (multiple simultaneous failures)

### Medium-term (Research)
- [ ] Compare individual recovery strategies (not just enabled/disabled)
- [ ] Control for identical fault schedules across configurations
- [ ] Expand task library beyond 5 predefined tasks
- [ ] Investigate semantic replanning with LLM-based recovery
- [ ] Explore compatibility with τ-bench / AgentBench

### Long-term (Production)
- [ ] Production deployment validation (Docker, cloud)
- [ ] CI/CD for automated benchmarking
- [ ] PDF/LaTeX export for research papers
- [ ] Multi-experiment comparison dashboard

---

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
- `app/dashboard/pages/overview.py` - Overview page
- `app/dashboard/pages/create_experiment.py` - Experiment creation
- `app/dashboard/pages/run_experiments.py` - Experiment execution
- `app/dashboard/pages/agent_comparison.py` - Architecture comparison
- `app/dashboard/pages/fault_analysis.py` - Fault analysis
- `app/dashboard/pages/execution_traces.py` - Trace inspection
- `app/dashboard/pages/reliability_metrics.py` - Reliability metrics
- `app/dashboard/pages/cost_latency_analysis.py` - Cost/latency analysis
- `app/dashboard/pages/research_results.py` - Research results

### Tests
- `tests/integration/test_experiment_integration.py` - 14 integration tests

### Configuration
- `requirements.txt` - Python dependencies
- `.env.example` - Environment template
- `.gitignore` - Git ignore rules (updated to include .env.production)
- `pytest.ini` - Pytest configuration

### Scripts
- `scripts/run_demo.py` - Demo experiment runner
- `scripts/deploy.sh` - Linux/macOS deployment (untested in production)
- `scripts/deploy.bat` - Windows deployment (untested in production)

---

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

---

## Research Compliance (Current State)

- ✅ All experiments use fixed random seeds for reproducibility
- ✅ No fabricated results - all metrics computed from actual execution traces
- ✅ Clear distinction between mock/simulated and real LLM results
- ⚠️ Statistical tests include confidence intervals and effect sizes (but sample sizes small)
- ⚠️ Rate limiting infrastructure ready for production API usage (untested)
- ❌ Real-model validation not yet performed
- ❌ Power analysis for sample size determination not done