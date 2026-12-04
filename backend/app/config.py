"""Application settings, startup validation, and YAML configuration loaders."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
VALID_LLM_PROVIDERS = frozenset(
    {"auto", "openai", "gemini", "anthropic", "deepseek", "ollama", "disabled"}
)


class RadarSettings(BaseSettings):
    """Runtime settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    radar_host: str = Field(default="127.0.0.1", alias="RADAR_HOST")
    radar_port: int = Field(default=8000, alias="RADAR_PORT")
    radar_db_path: Path = Field(default=REPO_ROOT / "data" / "radar.db", alias="RADAR_DB_PATH")
    radar_cache_dir: Path = Field(default=REPO_ROOT / "data" / "cache", alias="RADAR_CACHE_DIR")
    radar_sec_user_agent: str = Field(
        default="StocklySignalRadar gtm-research@analytos-candidate.example",
        alias="RADAR_SEC_USER_AGENT",
    )
    radar_llm_provider: str = Field(default="auto", alias="RADAR_LLM_PROVIDER")
    radar_llm_model: str = Field(default="", alias="RADAR_LLM_MODEL")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    deepseek_api_key: str = Field(default="", alias="DEEPSEEK_API_KEY")
    ollama_base_url: str = Field(default="http://127.0.0.1:11434", alias="OLLAMA_BASE_URL")
    adzuna_app_id: str = Field(default="", alias="ADZUNA_APP_ID")
    adzuna_app_key: str = Field(default="", alias="ADZUNA_APP_KEY")
    radar_crm_webhook_url: str = Field(default="", alias="RADAR_CRM_WEBHOOK_URL")
    radar_webhook_allowed_hosts: str = Field(default="", alias="RADAR_WEBHOOK_ALLOWED_HOSTS")
    request_timeout_seconds: float = 12.0
    max_concurrent_requests: int = 6

    def resolve_path(self, path_value: Path) -> Path:
        """Resolve relative configured paths against the repository root."""
        return path_value if path_value.is_absolute() else REPO_ROOT / path_value

    @property
    def webhook_allowed_hosts(self) -> tuple[str, ...]:
        """Return parsed optional host allowlist for outbound CRM webhooks."""
        return tuple(
            host.strip().lower()
            for host in self.radar_webhook_allowed_hosts.split(",")
            if host.strip()
        )


@lru_cache(maxsize=1)
def get_settings() -> RadarSettings:
    """Return cached runtime settings."""
    return RadarSettings()


def load_yaml_config(filename: str) -> dict[str, Any]:
    """Load a YAML configuration file from config/."""
    config_path = REPO_ROOT / "config" / filename
    with config_path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in config/{filename}")
    return data


def validate_startup_settings(settings: RadarSettings | None = None) -> RadarSettings:
    """Validate runtime settings and required YAML configuration files at server startup."""
    cfg = settings or get_settings()
    if cfg.radar_llm_provider.strip().lower() not in VALID_LLM_PROVIDERS:
        raise ValueError(f"Unsupported RADAR_LLM_PROVIDER: {cfg.radar_llm_provider}")
    if not (1 <= cfg.radar_port <= 65535):
        raise ValueError(f"Invalid RADAR_PORT: {cfg.radar_port}")
    if cfg.request_timeout_seconds <= 0 or cfg.max_concurrent_requests < 1:
        raise ValueError("HTTP client timeout and concurrency must be positive.")

    for config_name in ("signals.yaml", "icp.yaml", "sources.yaml"):
        load_yaml_config(config_name)

    cfg.resolve_path(cfg.radar_db_path).parent.mkdir(parents=True, exist_ok=True)
    cfg.resolve_path(cfg.radar_cache_dir).mkdir(parents=True, exist_ok=True)
    return cfg
