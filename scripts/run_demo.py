#!/usr/bin/env python
"""Demo script to run a complete AgentFailure Lab experiment."""

import sys
sys.path.insert(0, "D:/prooject")

from app.experiments.manager import experiment_manager


def run_demo():
    """Run a demonstration experiment."""
    print("=" * 60)
    print("AgentFailure Lab - Demo Experiment")
    print("=" * 60)

    print("\n[Creating quick experiment...]")
    comparison = experiment_manager.run_quick_experiment(
        task_name="api_retrieval_storage",
        fault_categories=["http_500", "timeout", "missing_fields"],
        repetitions=3
    )

    print("\n[Results Summary:]")
    print("-" * 60)

    configs = [
        ("Single Agent, No Recovery", comparison.single_agent_no_recovery),
        ("Single Agent, With Recovery", comparison.single_agent_with_recovery),
        ("Multi Agent, No Recovery", comparison.multi_agent_no_recovery),
        ("Multi Agent, With Recovery", comparison.multi_agent_with_recovery)
    ]

    for name, metrics in configs:
        if metrics and metrics.total_runs > 0:
            print(f"\n{name}:")
            print(f"  Total Runs:          {metrics.total_runs}")
            print(f"  Success Rate:        {metrics.task_success_rate*100:.1f}%")
            print(f"  Failure Detection:   {metrics.failure_detection_rate*100:.1f}%")
            print(f"  Recovery Success:    {metrics.recovery_success_rate*100:.1f}%")
            print(f"  Avg Task Latency:    {metrics.mean_task_latency_ms:.1f} ms")
            print(f"  Avg Tool Calls:      {metrics.mean_tool_calls:.1f}")
            print(f"  False Recovery:      {metrics.false_recovery_rate*100:.1f}%")
            if metrics.confidence_interval_95:
                ci = metrics.confidence_interval_95
                print(f"  95% CI:              [{ci['lower']*100:.1f}%, {ci['upper']*100:.1f}%]")

    print("\n" + "=" * 60)
    print("Demo completed successfully!")
    print("=" * 60)
    print("\nTo view the dashboard, run:")
    print("   streamlit run app/dashboard/main.py")
    print("\nThe dashboard will show:")
    print("   - Overview with comparative visualizations")
    print("   - Agent architecture comparisons")
    print("   - Fault injection analysis")
    print("   - Execution traces")
    print("   - Reliability metrics")
    print("   - Cost & latency analysis")
    print("   - Research results with statistical tests")


if __name__ == "__main__":
    run_demo()