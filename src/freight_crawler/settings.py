"""Runtime settings: config/settings.yaml (public defaults) + environment variables (secrets, never in Git)."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseModel):
    api_base_url: str | None = None
    api_key: str | None = Field(default=None, repr=False)
    api_timeout_seconds: float = 30.0
    api_batch_size: int = Field(default=50, ge=1, le=100)
    max_parallel_sources: int = Field(default=3, ge=1, le=10)
    item_retry_rounds: int = Field(default=2, ge=0, le=5)
    log_level: str = "INFO"
    sources_file: Path = ROOT / "config" / "sources.yaml"
    sources_overlay_file: Path | None = None  # private overrides, never committed

    @property
    def api_configured(self) -> bool:
        return bool(self.api_base_url and self.api_key)


def load_settings(path: str | Path | None = None) -> Settings:
    p = Path(path) if path else ROOT / "config" / "settings.yaml"
    data = yaml.safe_load(p.read_text("utf-8")) if p.exists() else {}
    data = data or {}
    env = os.environ
    data["api_base_url"] = env.get("FREIGHT_API_BASE_URL") or None
    data["api_key"] = env.get("FREIGHT_API_KEY") or None
    if env.get("CRAWLER_LOG_LEVEL"):
        data["log_level"] = env["CRAWLER_LOG_LEVEL"]
    if env.get("CRAWLER_SOURCES_OVERLAY"):
        data["sources_overlay_file"] = env["CRAWLER_SOURCES_OVERLAY"]
    for k in ("sources_file", "sources_overlay_file"):
        if data.get(k) and not Path(data[k]).is_absolute():
            data[k] = ROOT / data[k]
    return Settings(**data)
