"""Main entry point for AgentFailure Lab Streamlit Dashboard."""

import sys
import os

# Add project root to Python path so pages can import from app.*
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import streamlit as st

# Page configuration
st.set_page_config(
    page_title="AgentFailure Lab",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: 700;
        color: #1f2937;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1.25rem;
        color: #6b7280;
        margin-bottom: 2rem;
    }
    .metric-card {
        background: #f9fafb;
        border-radius: 0.5rem;
        padding: 1rem;
        border: 1px solid #e5e7eb;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 0.5rem;
    }
    .stTabs [data-baseweb="tab"] {
        padding: 0.5rem 1rem;
    }
</style>
""", unsafe_allow_html=True)

# Sidebar
with st.sidebar:
    st.markdown("""
    <div style="text-align: center; padding: 1rem;">
        <h1>🔬 AgentFailure Lab</h1>
        <p>Autonomous AI Agent Reliability Testing Framework</p>
    </div>
    """, unsafe_allow_html=True)

    st.divider()

    # Navigation
    page = st.radio(
        "Navigation",
        [
            "📊 Overview",
            "🔬 Create Experiment",
            "▶️ Run Experiments",
            "🤖 Agent Comparison",
            "💥 Fault Analysis",
            "🔍 Execution Traces",
            "📊 Reliability Metrics",
            "💰 Cost & Latency",
            "📚 Research Results"
        ],
        label_visibility="collapsed"
    )

    st.divider()

    # Quick stats
    from app.storage.database import experiment_repo
    experiments = experiment_repo.list(limit=5)
    st.metric("Recent Experiments", len(experiments))

    st.caption("v0.1.0 | Mock Mode Enabled")

# Page routing
if page == "📊 Overview":
    from app.dashboard.pages.overview import render_overview
    render_overview()
elif page == "🔬 Create Experiment":
    from app.dashboard.pages.create_experiment import render_create_experiment
    render_create_experiment()
elif page == "▶️ Run Experiments":
    from app.dashboard.pages.run_experiments import render_run_experiments
    render_run_experiments()
elif page == "🤖 Agent Comparison":
    from app.dashboard.pages.agent_comparison import render_agent_comparison
    render_agent_comparison()
elif page == "💥 Fault Analysis":
    from app.dashboard.pages.fault_analysis import render_fault_analysis
    render_fault_analysis()
elif page == "🔍 Execution Traces":
    from app.dashboard.pages.execution_traces import render_execution_traces
    render_execution_traces()
elif page == "📊 Reliability Metrics":
    from app.dashboard.pages.reliability_metrics import render_reliability_metrics
    render_reliability_metrics()
elif page == "💰 Cost & Latency":
    from app.dashboard.pages.cost_latency_analysis import render_cost_latency_analysis
    render_cost_latency_analysis()
elif page == "📚 Research Results":
    from app.dashboard.pages.research_results import render_research_results
    render_research_results()