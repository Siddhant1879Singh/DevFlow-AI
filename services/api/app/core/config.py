from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "DevFlow AI"
    app_env: str = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"

    # Database & queue
    database_url: str = Field(
        default="sqlite:///./devflow.db",
        description="PostgreSQL URL in production, SQLite supported for local dev/tests.",
    )
    redis_url: str = "redis://localhost:6379/0"

    # Security
    secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-production-32chars",
        min_length=16,
    )
    encryption_key: str | None = Field(
        default=None,
        description="Optional Fernet base64 key. Derived deterministically from secret_key if omitted.",
    )
    access_token_expire_minutes: int = 60 * 24
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    max_request_body_bytes: int = 10 * 1024 * 1024  # 10 MB
    rate_limit_requests_per_minute: int = 120

    # Workspaces & artifacts
    workspaces_root: str = str(Path(os.getcwd()) / ".devflow_data" / "workspaces")
    artifacts_root: str = str(Path(os.getcwd()) / ".devflow_data" / "artifacts")

    # Sandbox
    sandbox_mode: str = "auto"  # "docker" | "restricted_local" | "auto"
    sandbox_docker_image: str = "python:3.11-slim"
    sandbox_timeout_seconds: int = 120
    sandbox_memory_limit: str = "512m"
    sandbox_cpu_limit: str = "1.0"

    # Agent defaults
    default_max_repair_attempts: int = 3
    default_planning_model: str = "openai/gpt-4o-mini"
    default_coding_model: str = "openai/gpt-4o-mini"
    default_testing_model: str = "openai/gpt-4o-mini"
    default_repair_model: str = "openai/gpt-4o-mini"
    default_review_model: str = "anthropic/claude-3-5-sonnet-20241022"
    llm_timeout_seconds: int = 90

    # Optional server-level provider keys (workspace keys take precedence)
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    github_token: str | None = None

    # LangFuse observability (optional)
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "https://cloud.langfuse.com"

    # Worker execution mode: "thread" for embedded dev worker, "redis" for external worker
    task_runner_mode: str = "thread"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.workspaces_root).mkdir(parents=True, exist_ok=True)
    Path(settings.artifacts_root).mkdir(parents=True, exist_ok=True)
    return settings
