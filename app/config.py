"""Configuration management for AgentFailure Lab."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # NVIDIA NIM Model Configuration
    nvidia_nim_api_key: Optional[str] = Field(default=None, description="NVIDIA NIM API key")
    nvidia_nim_base_url: str = Field(
        default="https://integrate.api.nvidia.com/v1",
        description="NVIDIA NIM API base URL"
    )
    nvidia_nim_model: str = Field(
        default="nvidia/nemotron-3-ultra-550b-a55b",
        description="Model identifier"
    )

    # Rate Limiting
    max_requests_per_minute: int = Field(default=25, ge=1, le=60)
    min_request_interval_seconds: float = Field(default=3.0, ge=0.1, le=60.0)
    enable_rate_limiting: bool = Field(default=True)

    # Experiment Budgets
    max_experiment_iterations: int = Field(default=100, ge=1, le=10000)
    max_model_calls_per_experiment: int = Field(default=500, ge=1, le=100000)
    experiment_timeout_seconds: int = Field(default=300, ge=1, le=3600)

    # Mock Mode
    mock_mode: bool = Field(default=True)

    # Database
    database_url: str = Field(default="sqlite:///./agentfailure_lab.db")

    # Logging
    log_level: str = Field(default="INFO")
    log_format: str = Field(default="json")


# Global settings instance
settings = Settings()