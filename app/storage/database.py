"""SQLite database storage for AgentFailure Lab."""

from sqlalchemy import (
    create_engine, Column, String, Integer, Float, DateTime, Text, Boolean,
    ForeignKey, JSON, Index, Enum as SQLEnum
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from sqlalchemy.dialects.sqlite import JSON as SQLiteJSON
from datetime import datetime
from typing import Optional, List, Dict, Any
import json

from app.config import settings

Base = declarative_base()


class ExperimentModel(Base):
    __tablename__ = "experiments"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(Text)
    config_json = Column(SQLiteJSON, nullable=False)
    status = Column(String, default="created")
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    error = Column(Text, nullable=True)

    runs = relationship("RunModel", back_populates="experiment", cascade="all, delete-orphan")


class RunModel(Base):
    __tablename__ = "runs"

    id = Column(String, primary_key=True)
    experiment_id = Column(String, ForeignKey("experiments.id"), nullable=False, index=True)
    task_id = Column(String, nullable=False, index=True)
    architecture = Column(String, nullable=False)
    recovery_mode = Column(String, nullable=False)
    fault_category = Column(String, nullable=True)
    fault_config_json = Column(SQLiteJSON, nullable=True)
    agent_config_json = Column(SQLiteJSON, nullable=False)
    trace_json = Column(SQLiteJSON, nullable=True)
    status = Column(String, default="created")
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    error = Column(Text, nullable=True)

    experiment = relationship("ExperimentModel", back_populates="runs")
    metrics = relationship("RunMetricsModel", back_populates="run", cascade="all, delete-orphan", uselist=False)


class RunMetricsModel(Base):
    __tablename__ = "run_metrics"

    run_id = Column(String, ForeignKey("runs.id"), primary_key=True)
    task_id = Column(String, nullable=False, index=True)
    architecture = Column(String, nullable=False)
    recovery_mode = Column(String, nullable=False)
    fault_category = Column(String, nullable=True)

    task_success = Column(Boolean, default=False)
    failure_detected = Column(Boolean, default=False)
    failure_detected_count = Column(Integer, default=0)
    injected_failure_count = Column(Integer, default=0)
    recovery_attempted = Column(Boolean, default=False)
    recovery_successful = Column(Boolean, default=False)
    recovery_latency_ms = Column(Float, default=0.0)
    task_latency_ms = Column(Float, default=0.0)
    token_usage_json = Column(SQLiteJSON, default={})
    tool_calls = Column(Integer, default=0)
    model_calls = Column(Integer, default=0)
    retry_count = Column(Integer, default=0)
    false_recovery_count = Column(Integer, default=0)
    unnecessary_retry_count = Column(Integer, default=0)
    verification_success = Column(Boolean, default=False)
    graceful_failure = Column(Boolean, default=False)
    failure_propagation_count = Column(Integer, default=0)

    run = relationship("RunModel", back_populates="metrics")


class AggregatedMetricsModel(Base):
    __tablename__ = "aggregated_metrics"

    id = Column(String, primary_key=True)
    experiment_id = Column(String, ForeignKey("experiments.id"), nullable=False, index=True)
    architecture = Column(String, nullable=False)
    recovery_mode = Column(String, nullable=False)
    fault_category = Column(String, nullable=True)

    total_runs = Column(Integer, default=0)
    successful_runs = Column(Integer, default=0)
    task_success_rate = Column(Float, default=0.0)
    failure_detection_rate = Column(Float, default=0.0)
    recovery_success_rate = Column(Float, default=0.0)
    mean_recovery_latency_ms = Column(Float, default=0.0)
    mean_task_latency_ms = Column(Float, default=0.0)
    std_task_latency_ms = Column(Float, default=0.0)
    total_token_usage_json = Column(SQLiteJSON, default={})
    mean_tool_calls = Column(Float, default=0.0)
    mean_model_calls = Column(Float, default=0.0)
    mean_retry_count = Column(Float, default=0.0)
    false_recovery_rate = Column(Float, default=0.0)
    unnecessary_retry_rate = Column(Float, default=0.0)
    verification_success_rate = Column(Float, default=0.0)
    graceful_failure_rate = Column(Float, default=0.0)
    mean_failure_propagation = Column(Float, default=0.0)
    confidence_interval_json = Column(SQLiteJSON, nullable=True)
    computed_at = Column(DateTime, default=datetime.utcnow)


class FaultInjectionLogModel(Base):
    __tablename__ = "fault_injection_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String, ForeignKey("runs.id"), nullable=False, index=True)
    fault_id = Column(String, nullable=False)
    category = Column(String, nullable=False)
    severity = Column(String, nullable=False)
    tool_name = Column(String, nullable=False)
    step = Column(Integer, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    original_output_json = Column(SQLiteJSON, nullable=True)
    modified_output_json = Column(SQLiteJSON, nullable=True)


class RecoveryAttemptLogModel(Base):
    __tablename__ = "recovery_attempt_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String, ForeignKey("runs.id"), nullable=False, index=True)
    attempt_id = Column(String, nullable=False)
    fault_category = Column(String, nullable=False)
    fault_severity = Column(String, nullable=False)
    recovery_action = Column(String, nullable=False)
    success = Column(Boolean, default=False)
    latency_ms = Column(Float, default=0.0)
    tool_name = Column(String, nullable=False)
    step_number = Column(Integer, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    details_json = Column(SQLiteJSON, default={})


# Database manager
class DatabaseManager:
    """Manages database connections and operations."""

    def __init__(self, database_url: Optional[str] = None):
        self.database_url = database_url or settings.database_url
        self.engine = create_engine(self.database_url, echo=False)
        self.SessionLocal = sessionmaker(bind=self.engine)

    def init_db(self) -> None:
        """Initialize database tables."""
        Base.metadata.create_all(self.engine)

    def get_session(self):
        """Get a new database session."""
        return self.SessionLocal()

    def close(self) -> None:
        """Close database connections."""
        self.engine.dispose()


# Repository classes
class ExperimentRepository:
    """Repository for experiment operations."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def create(self, experiment_data: Dict[str, Any]) -> ExperimentModel:
        """Create a new experiment."""
        session = self.db.get_session()
        try:
            exp = ExperimentModel(**experiment_data)
            session.add(exp)
            session.commit()
            session.refresh(exp)
            return exp
        finally:
            session.close()

    def get(self, experiment_id: str) -> Optional[ExperimentModel]:
        """Get experiment by ID."""
        session = self.db.get_session()
        try:
            return session.query(ExperimentModel).filter(ExperimentModel.id == experiment_id).first()
        finally:
            session.close()

    def list(self, limit: int = 100, offset: int = 0) -> List[ExperimentModel]:
        """List experiments."""
        session = self.db.get_session()
        try:
            return session.query(ExperimentModel).order_by(ExperimentModel.created_at.desc()).offset(offset).limit(limit).all()
        finally:
            session.close()

    def update_status(self, experiment_id: str, status: str, error: Optional[str] = None) -> None:
        """Update experiment status."""
        session = self.db.get_session()
        try:
            exp = session.query(ExperimentModel).filter(ExperimentModel.id == experiment_id).first()
            if exp:
                exp.status = status
                if error:
                    exp.error = error
                if status in ["completed", "failed", "cancelled"]:
                    exp.completed_at = datetime.utcnow()
                session.commit()
        finally:
            session.close()


class RunRepository:
    """Repository for run operations."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def create(self, run_data: Dict[str, Any]) -> RunModel:
        """Create a new run."""
        session = self.db.get_session()
        try:
            run = RunModel(**run_data)
            session.add(run)
            session.commit()
            session.refresh(run)
            return run
        finally:
            session.close()

    def get(self, run_id: str) -> Optional[RunModel]:
        """Get run by ID."""
        session = self.db.get_session()
        try:
            return session.query(RunModel).filter(RunModel.id == run_id).first()
        finally:
            session.close()

    def list_by_experiment(self, experiment_id: str) -> List[RunModel]:
        """List runs for an experiment."""
        session = self.db.get_session()
        try:
            return session.query(RunModel).filter(RunModel.experiment_id == experiment_id).all()
        finally:
            session.close()

    def update(self, run_id: str, updates: Dict[str, Any]) -> None:
        """Update run data."""
        session = self.db.get_session()
        try:
            run = session.query(RunModel).filter(RunModel.id == run_id).first()
            if run:
                for key, value in updates.items():
                    setattr(run, key, value)
                session.commit()
        finally:
            session.close()


class MetricsRepository:
    """Repository for metrics operations."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def save_run_metrics(self, metrics_data: Dict[str, Any]) -> RunMetricsModel:
        """Save run metrics."""
        session = self.db.get_session()
        try:
            metrics = RunMetricsModel(**metrics_data)
            session.merge(metrics)
            session.commit()
            return metrics
        finally:
            session.close()

    def get_run_metrics(self, run_id: str) -> Optional[RunMetricsModel]:
        """Get metrics for a run."""
        session = self.db.get_session()
        try:
            return session.query(RunMetricsModel).filter(RunMetricsModel.run_id == run_id).first()
        finally:
            session.close()

    def list_by_experiment(self, experiment_id: str) -> List[RunMetricsModel]:
        """List metrics for all runs in an experiment."""
        session = self.db.get_session()
        try:
            return session.query(RunMetricsModel).join(RunModel).filter(RunModel.experiment_id == experiment_id).all()
        finally:
            session.close()

    def save_aggregated_metrics(self, metrics_data: Dict[str, Any]) -> AggregatedMetricsModel:
        """Save aggregated metrics (upsert)."""
        session = self.db.get_session()
        try:
            metrics = AggregatedMetricsModel(**metrics_data)
            session.merge(metrics)
            session.commit()
            return metrics
        finally:
            session.close()

    def get_aggregated_metrics(self, experiment_id: str, architecture: str, recovery_mode: str,
                               fault_category: Optional[str] = None) -> Optional[AggregatedMetricsModel]:
        """Get aggregated metrics for a configuration."""
        session = self.db.get_session()
        try:
            query = session.query(AggregatedMetricsModel).filter(
                AggregatedMetricsModel.experiment_id == experiment_id,
                AggregatedMetricsModel.architecture == architecture,
                AggregatedMetricsModel.recovery_mode == recovery_mode
            )
            if fault_category:
                query = query.filter(AggregatedMetricsModel.fault_category == fault_category)
            return query.first()
        finally:
            session.close()

    def list_aggregated_by_experiment(self, experiment_id: str) -> List[AggregatedMetricsModel]:
        """List all aggregated metrics for an experiment."""
        session = self.db.get_session()
        try:
            return session.query(AggregatedMetricsModel).filter(
                AggregatedMetricsModel.experiment_id == experiment_id
            ).all()
        finally:
            session.close()


class FaultLogRepository:
    """Repository for fault injection logs."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def log_fault(self, run_id: str, fault_data: Dict[str, Any]) -> FaultInjectionLogModel:
        """Log a fault injection."""
        session = self.db.get_session()
        try:
            log = FaultInjectionLogModel(run_id=run_id, **fault_data)
            session.add(log)
            session.commit()
            return log
        finally:
            session.close()

    def get_by_run(self, run_id: str) -> List[FaultInjectionLogModel]:
        """Get fault logs for a run."""
        session = self.db.get_session()
        try:
            return session.query(FaultInjectionLogModel).filter(FaultInjectionLogModel.run_id == run_id).all()
        finally:
            session.close()


class RecoveryLogRepository:
    """Repository for recovery attempt logs."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def log_attempt(self, run_id: str, attempt_data: Dict[str, Any]) -> RecoveryAttemptLogModel:
        """Log a recovery attempt."""
        session = self.db.get_session()
        try:
            log = RecoveryAttemptLogModel(run_id=run_id, **attempt_data)
            session.add(log)
            session.commit()
            return log
        finally:
            session.close()

    def get_by_run(self, run_id: str) -> List[RecoveryAttemptLogModel]:
        """Get recovery logs for a run."""
        session = self.db.get_session()
        try:
            return session.query(RecoveryAttemptLogModel).filter(RecoveryAttemptLogModel.run_id == run_id).all()
        finally:
            session.close()


# Global database manager instance
db_manager = DatabaseManager()
experiment_repo = ExperimentRepository(db_manager)
run_repo = RunRepository(db_manager)
metrics_repo = MetricsRepository(db_manager)
fault_log_repo = FaultLogRepository(db_manager)
recovery_log_repo = RecoveryLogRepository(db_manager)