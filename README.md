# AgentFailure Lab

> **Autonomous AI Agent Reliability Testing Framework**

A lightweight, standardized fault-injection and recovery-analysis framework for evaluating the reliability of autonomous AI agents. Built for reproducible research with a comprehensive Streamlit dashboard.

## Research Question

> *"Can a lightweight, standardized fault-injection and recovery-analysis framework improve the reliability of autonomous AI agents while maintaining an acceptable computational overhead?"*

## Features

### Core Framework
- **Four Experimental Configurations**: Single-agent vs Multi-agent × With/Without Recovery
- **12 Fault Categories**: API unavailable, HTTP 500/429, timeout, missing fields, malformed JSON, partial/stale data, incorrect response, tool failure, contradictory instructions, silent no-op
- **7 Recovery Strategies**: Retry, exponential backoff, input validation, alternative tool, replanning, result verification, graceful failure
- **5 Pre-defined Tasks**: API retrieval & storage, multi-step processing, file retrieval & validation, data transformation & verification, multi-tool workflow
- **Deterministic Execution**: Fixed seeds for reproducible experiments
- **Mock Mode**: Runs without any external API calls

### Streamlit Dashboard (9 Pages)
1. **Overview** - Experiment summary with comparative visualizations
2. **Create Experiment** - Interactive configuration wizard
3. **Run Experiments** - Real-time execution with progress tracking
4. **Agent Comparison** - Side-by-side architecture analysis
5. **Fault Analysis** - Fault injection and recovery effectiveness
6. **Execution Traces** - Step-by-step trace inspection with timelines
7. **Reliability Metrics** - Consistency, failure propagation, pass-k analysis
8. **Cost & Latency** - Token usage, computational overhead, cost estimation
9. **Research Results** - Statistical tests, effect sizes, confidence intervals

### Technical Stack
- **Python 3.11+**
- **Pydantic v2** - Data validation and settings
- **SQLAlchemy 2.0** - SQLite persistence
- **Streamlit** - Interactive dashboard
- **Plotly** - Interactive visualizations
- **Pytest** - Integration testing

## Quick Start

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd agentfailure-lab

# Install dependencies
pip install -r requirements.txt

# Configure environment (optional - uses mock mode by default)
cp .env.example .env
# Edit .env with your NVIDIA NIM credentials if using real model
```

### Run Demo Experiment

```bash
python scripts/run_demo.py
```

Expected output shows comparison of all four configurations with metrics.

### Start Dashboard

```bash
streamlit run app/dashboard/main.py
```

Navigate to `http://localhost:8501` to explore the dashboard.

### Run Tests

```bash
# All integration tests
python -m pytest tests/integration/test_experiment_integration.py -v

# With coverage
python -m pytest tests/ -v --cov=app
```

## Architecture

```
agentfailure-lab/
├── app/
│   ├── agents/           # Single & multi-agent implementations
│   ├── tasks/            # Simulated tools & task definitions
│   ├── faults/           # Fault injection engine
│   ├── recovery/         # Recovery strategies
│   ├── storage/          # SQLite database models
│   ├── evaluation/       # Metrics calculation
│   ├── experiments/      # Experiment orchestration
│   ├── dashboard/        # Streamlit dashboard (9 pages)
│   └── config.py         # Configuration management
├── tests/                # Integration tests
├── scripts/              # Demo and utility scripts
├── requirements.txt
├── .env.example
└── README.md
```

## Experimental Configurations

The framework compares four configurations:

| Configuration | Architecture | Recovery | Description |
|--------------|--------------|----------|-------------|
| Single, No Recovery | Single Agent | None | Baseline |
| Single, With Recovery | Single Agent | Basic/Advanced | Recovery on single agent |
| Multi, No Recovery | Planner + Workers + Aggregator | None | Multi-agent baseline |
| Multi, With Recovery | Planner + Workers + Aggregator | Basic/Advanced | Full recovery stack |

## Example Experiment

```python
from app.experiments.manager import experiment_manager
from app.tasks.task_definitions import get_task
from app.faults.fault_engine import create_fault_config
from app.models import *

# Create experiment
config = ExperimentConfig(
    experiment_id=ExperimentId(),
    name="my_experiment",
    description="Test experiment",
    task_definitions=[get_task("api_retrieval_storage")],
    agent_configs=[...],  # Single agent configs
    multi_agent_configs=[...],  # Multi agent configs
    fault_configs=[
        create_fault_config(FaultCategory.HTTP_500, "api_data_retrieval")
    ],
    repetitions=5,
    random_seed=42,
    mock_mode=True
)

exp_id = experiment_manager.create_experiment(config)
results = experiment_manager.run_experiment(exp_id.value)
comparison = experiment_manager.evaluator.evaluate_experiment(exp_id)
```

## Key Metrics

All metrics computed from actual execution traces (no fabricated data):

- **Task Success Rate**: Successful runs / Total runs
- **Failure Detection Rate**: Detected faults / Injected faults
- **Recovery Success Rate**: Successful recoveries / Eligible recoveries
- **Recovery Latency**: Time from failure to successful recovery
- **Task Latency**: Total execution time
- **Token Consumption**: Prompt + completion tokens (when using LLM)
- **Tool Calls**: Number of tool invocations
- **False Recovery Rate**: Recoveries that didn't lead to task success
- **Failure Propagation**: Downstream steps affected by original failure
- **Pass@k**: Probability of ≥1 success in k repetitions

## NVIDIA NIM Integration

Configure in `.env`:
```bash
NVIDIA_NIM_API_KEY=your-api-key
NVIDIA_NIM_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_NIM_MODEL=nvidia/nemotron-3-ultra-550b-a55b
MAX_REQUESTS_PER_MINUTE=25
MIN_REQUEST_INTERVAL_SECONDS=3.0
MOCK_MODE=false  # Set to false to use real model
```

Rate limiting is enforced centrally with exponential backoff and Retry-After header respect.

## Research Compliance

- ✅ Reproducible experiments with fixed seeds
- ✅ No fabricated results - all metrics from execution traces
- ✅ Clear mock vs real LLM distinction
- ✅ Statistical tests with confidence intervals
- ✅ Effect size reporting (Cohen's d)
- ✅ Rate limiting for API cost control
- ✅ Export to CSV/Markdown for publication

## Limitations

1. **Mock Mode Default**: Real LLM integration requires API credentials
2. **Simulated Tools**: Tasks use deterministic simulated tools, not real APIs
3. **Limited Fault Combinations**: Compound faults need further development
4. **Statistical Power**: Default 3-5 repetitions limits significance testing
5. **Single Task Type**: More diverse task library needed

## Roadmap

- [ ] Real NVIDIA NIM integration testing
- [ ] τ-bench / AgentBench compatible tasks
- [ ] LLM-based recovery (semantic replanning)
- [ ] Compound fault injection scenarios
- [ ] Multi-experiment comparison view
- [ ] PDF/LaTeX export for papers
- [ ] CI/CD for automated benchmarking

## License

MIT License - See LICENSE file for details.

## Citation

If you use AgentFailure Lab in your research, please cite:

```bibtex
@software{agentfailure_lab,
  title = {AgentFailure Lab: Autonomous AI Agent Reliability Testing Framework},
  author = {AgentFailure Lab Contributors},
  year = {2024},
  url = {https://github.com/...}
}
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## Support

For questions, issues, or contributions, please open a GitHub issue.