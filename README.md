# AgentFailure Lab

> Studying failure and recovery in autonomous AI agents

AgentFailure Lab is an experimental Python project that investigates how autonomous AI agents behave when their tools fail, return unexpected information, or provide incomplete results.

The project focuses on a simple question:

**Does adding recovery mechanisms make AI agents more reliable, and what does that reliability cost?**

---

## Why I Started This Project

AI agents can complete tasks involving multiple steps and external tools. However, a failure in one step can cascade and affect everything that follows.

I wanted to explore what happens when these failures are introduced deliberately rather than waiting for them to occur naturally. The initial approach compares single-agent and multi-agent workflows under controlled failure conditions.

---

## What I'm Building

The current prototype includes:

- **Fault injection system** for simulating tool and response failures (11 categories: API unavailable, HTTP 500/429, timeout, missing fields, malformed JSON, partial data, stale data, incorrect response, tool execution failure, contradictory instructions, silent no-op)
- **Recovery mechanisms**: retry, exponential backoff, input validation, alternative tool, replanning, result verification, graceful failure
- **Single-agent and multi-agent** execution configurations (planner + workers + aggregator)
- **Predefined experimental tasks** (5 tasks: API retrieval & storage, multi-step processing, file retrieval & validation, data transformation & verification, multi-tool workflow)
- **Execution traces and reliability metrics** with deterministic seeds for reproducibility
- **Streamlit dashboard** (9 pages) for inspecting experiment results

---

## Experimental Approach

The framework currently compares four configurations:

| Configuration | Architecture | Recovery |
|---------------|--------------|----------|
| Single, No Recovery | Single Agent | None |
| Single, With Recovery | Single Agent | Basic/Advanced |
| Multi, No Recovery | Planner + Workers + Aggregator | None |
| Multi, With Recovery | Planner + Workers + Aggregator | Basic/Advanced |

Experiments run in **mock mode** by default (no external model calls), allowing controlled testing before introducing real LLM behaviour. Real-model validation is an area of active development.

---

## Technology Stack

- **Python 3.11+**
- **Pydantic v2** — Data validation and settings
- **SQLAlchemy 2.0** — SQLite persistence
- **Streamlit** — Interactive dashboard
- **Plotly** — Interactive visualizations
- **Pytest** — Integration testing

---

## Current Status

This is an ongoing research prototype.

The current implementation focuses on controlled experiments using simulated tools. Real-model validation, broader fault scenarios, and more extensive statistical evaluation remain areas of development.

I am particularly interested in understanding the trade-offs between reliability, execution time, and computational cost.

---

## Quick Start

### Installation

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/agentfailure-lab.git
cd agentfailure-lab

# Install dependencies
pip install -r requirements.txt

# Configure environment (optional — uses mock mode by default)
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

---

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

---

## Key Metrics (Computed from Execution Traces)

All metrics are derived from actual execution traces — no fabricated data:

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
- **Cost per Successful Task**: Total experiment cost / Successful tasks

---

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

---

## Limitations (Be Honest)

1. **Mock Mode Default**: Real LLM integration requires API credentials and is not yet extensively tested
2. **Simulated Tools**: Tasks use deterministic simulated tools, not real APIs
3. **Limited Fault Combinations**: Compound faults (multiple simultaneous failures) need further development
4. **Statistical Power**: Default 3–5 repetitions limits significance testing; pilot experiments should estimate variability first
5. **Task Library**: 5 predefined tasks; more diverse task types needed
6. **Controlled Variables**: Current design doesn't fully control for tool calls, model selection, or execution budget across architectures
7. **Generalization**: Findings from simulated tools may not generalize to production AI agents with real LLM behaviour

---

## Research Questions I'm Exploring

- How does recovery overhead (latency, tokens, cost) scale with fault severity?
- Do individual recovery strategies (retry vs. validation vs. replanning) have different cost/reliability profiles?
- What is the cost per successful task for each configuration?
- How do compound failures change the reliability landscape?
- Can we establish confidence intervals that are meaningful for agent reliability?

---

## Future Work

- [ ] Validate experiments using real language models (NVIDIA NIM)
- [ ] Introduce compound failure scenarios
- [ ] Investigate recovery strategies involving semantic replanning
- [ ] Expand experimental task library
- [ ] Improve statistical evaluation (power analysis, sample size determination)
- [ ] Explore compatibility with existing agent evaluation benchmarks (τ-bench, AgentBench)
- [ ] Implement cost per successful task metric

---

## Project Structure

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
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── README.md
├── LICENSE
├── DEPLOYMENT.md
├── Makefile
└── pytest.ini
```

---

## License

MIT License — See LICENSE file for details.

---

## Citation

If you use AgentFailure Lab in your research, please cite:

```bibtex
@software{agentfailure_lab,
  title = {AgentFailure Lab: An Experimental Framework for AI Agent Reliability Testing},
  author = {D. Yuvaraj},
  year = {2025},
  url = {https://github.com/YOUR_USERNAME/agentfailure-lab}
}
```

---

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

---

## Author

**Yuvaraj D.** — Independent exploration of AI agent reliability, fault tolerance, and autonomous system evaluation.

---

## Development Log

See [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) for a record of real engineering decisions, what failed, and what changed during development.