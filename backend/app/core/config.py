"""Application settings loaded from environment / .env files."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent

DEFAULT_DEV_SECRET = "dev-only-change-me-before-any-non-local-use"


class Settings(BaseSettings):
    """Runtime configuration.

    Values are loaded from (in order) the project-root ``.env`` and
    ``backend/.env``; real environment variables always win.
    """

    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "HR Workflow Automation"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    frontend_origin: str = "http://localhost:5173"

    # Auth
    secret_key: SecretStr = SecretStr(DEFAULT_DEV_SECRET)
    algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=120, ge=5, le=1440)
    login_rate_limit_per_minute: int = Field(default=20, ge=1, le=1000)

    # Database
    database_url: str = "sqlite:///./data/hr_workflow.db"
    checkpoint_db_path: str = "./data/langgraph_checkpoints.db"

    # LLM gateway (OpenRouter free models, optional Ollama fallback)
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_app_name: str = "HR Workflow Automation"
    openrouter_app_url: str = "http://localhost:8000"
    openrouter_model: str = ""
    openrouter_fallback_models: str = ""
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    llm_max_retries: int = Field(default=3, ge=0, le=10)
    llm_backoff_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    llm_timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    ollama_enabled: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"

    # Policy RAG (local Chroma + local MiniLM embeddings)
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_dir: str = "./data/chroma"
    policy_dir: str = "./seed_data/policies"
    rag_top_k: int = Field(default=4, ge=1, le=10)
    rag_min_similarity: float = Field(default=0.2, ge=0.0, le=1.0)
    rag_collection: str = "hr_policies"

    # Recruitment resumes (local text storage, no external service)
    resume_dir: str = "./data/resumes"

    # Employee documents (local file storage, no external service)
    document_dir: str = "./data/documents"

    # Logging / privacy
    log_level: str = "INFO"
    mask_pii_in_logs: bool = True

    # Demo seed accounts (fake data only; override in .env)
    seed_admin_email: str = "admin@hrdemo.com"
    seed_admin_password: SecretStr = SecretStr("HrAdmin@123")
    seed_hr_email: str = "hr@hrdemo.com"
    seed_hr_password: SecretStr = SecretStr("HrExec@123")
    seed_employee_email: str = "employee@hrdemo.com"
    seed_employee_password: SecretStr = SecretStr("Employee@123")

    @model_validator(mode="after")
    def _guard_production_secret(self) -> "Settings":
        if self.app_env == "production" and self.secret_key.get_secret_value() == DEFAULT_DEV_SECRET:
            raise ValueError("SECRET_KEY must be changed in production")
        return self

    @property
    def resolved_database_url(self) -> str:
        """Resolve relative SQLite paths against the backend directory."""
        url = self.database_url
        prefix = "sqlite:///./"
        if url.startswith(prefix):
            relative = url[len(prefix) :]
            path = (BACKEND_DIR / relative).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{path.as_posix()}"
        return url

    @property
    def resolved_checkpoint_db_path(self) -> Path:
        """Resolve the LangGraph SQLite checkpoint path against the backend dir."""
        path = Path(self.checkpoint_db_path)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def resolved_chroma_dir(self) -> Path:
        """Resolve the local Chroma persistence directory."""
        path = Path(self.chroma_dir)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def resolved_policy_dir(self) -> Path:
        """Resolve the folder containing the policy PDFs."""
        path = Path(self.policy_dir)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return path

    @property
    def resolved_resume_dir(self) -> Path:
        """Resolve the folder that stores uploaded resume text."""
        path = Path(self.resume_dir)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def resolved_document_dir(self) -> Path:
        """Resolve the folder that stores uploaded employee documents."""
        path = Path(self.document_dir)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def backend_dir(self) -> Path:
        """Absolute path of the backend folder (for relative seed paths)."""
        return BACKEND_DIR

    @property
    def is_sqlite(self) -> bool:
        return self.resolved_database_url.startswith("sqlite")

    @property
    def openrouter_models(self) -> list[str]:
        """Ordered free-model list: primary first, then fallbacks."""
        seen: list[str] = []
        for value in [self.openrouter_model, *self.openrouter_fallback_models.split(",")]:
            model = value.strip()
            if model and model not in seen:
                seen.append(model)
        return seen

    @property
    def llm_configured(self) -> bool:
        has_openrouter = bool(
            self.openrouter_api_key.get_secret_value() and self.openrouter_models
        )
        has_ollama = bool(self.ollama_enabled and self.ollama_model)
        return has_openrouter or has_ollama


@lru_cache
def get_settings() -> Settings:
    return Settings()
