"""Configuration loading and validation for pathway-rag-example."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from dotenv import dotenv_values

DEFAULT_BASE_URL = "http://127.0.0.1:8000"


class ConfigError(ValueError):
    """Raised when Pathway RAG client or server settings are invalid."""


def _validate_base_url(raw: str) -> str:
    cleaned = raw.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ConfigError(
            f"Invalid PATHWAY_BASE_URL={raw!r}. Must be an http:// or https:// URL with host."
        )
    return cleaned


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings for Pathway v0.35.0 live RAG."""

    base_url: str = DEFAULT_BASE_URL
    api_key: str | None = field(default=None, repr=False)
    openai_api_key: str | None = field(default=None, repr=False)
    watch_dir: Path = Path("data/live_docs")
    timeout_seconds: float = 60.0
    provider: str = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    chat_model: str = "qwen2.5:3b"
    embed_model: str = "nomic-embed-text"

    def __post_init__(self) -> None:
        object.__setattr__(self, "base_url", _validate_base_url(self.base_url))
        if not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ConfigError(
                f"Invalid PATHWAY_TIMEOUT_SECONDS={self.timeout_seconds!r}. Must be finite and > 0."
            )
        if self.provider not in {"ollama", "openai"}:
            raise ConfigError(
                f"Invalid PATHWAY_PROVIDER={self.provider!r}. Expected 'ollama' or 'openai'."
            )


def _get_env(env_map: dict[str, str], name: str, default: str = "") -> str:
    return env_map.get(name, default).strip()


def _parse_float(env_map: dict[str, str], name: str, default: float) -> float:
    raw = _get_env(env_map, name)
    if not raw:
        return default
    try:
        val = float(raw)
    except ValueError as exc:
        raise ConfigError(f"Invalid float for {name}={raw!r}.") from exc
    if not math.isfinite(val) or val <= 0:
        raise ConfigError(f"Invalid {name}={raw!r}. Must be a finite number > 0.")
    return val


def load_settings(env_file: Path | None = None) -> Settings:
    """Load settings from optional `.env` and process env without mutating `os.environ`."""
    if env_file is not None:
        target_env = env_file
    else:
        env_override = os.getenv("RAG_ENV_FILE", "").strip()
        target_env = Path(env_override) if env_override else Path(".env")

    merged: dict[str, str] = {}
    if target_env.is_file():
        for k, v in dotenv_values(target_env).items():
            if v is not None:
                merged[k] = v
    merged.update(os.environ)

    provider = _get_env(merged, "PATHWAY_PROVIDER", "ollama") or "ollama"
    default_chat = "gpt-4o-mini" if provider == "openai" else "qwen2.5:3b"
    default_embed = "text-embedding-3-small" if provider == "openai" else "nomic-embed-text"

    return Settings(
        base_url=_get_env(merged, "PATHWAY_BASE_URL", DEFAULT_BASE_URL) or DEFAULT_BASE_URL,
        api_key=_get_env(merged, "PATHWAY_API_KEY") or None,
        openai_api_key=_get_env(merged, "OPENAI_API_KEY") or None,
        watch_dir=Path(_get_env(merged, "PATHWAY_WATCH_DIR") or "data/live_docs"),
        timeout_seconds=_parse_float(merged, "PATHWAY_TIMEOUT_SECONDS", 60.0),
        provider=provider,
        ollama_base_url=_get_env(merged, "OLLAMA_BASE_URL", "http://127.0.0.1:11434") or "http://127.0.0.1:11434",
        chat_model=_get_env(merged, "PATHWAY_CHAT_MODEL") or default_chat,
        embed_model=_get_env(merged, "PATHWAY_EMBED_MODEL") or default_embed,
    )
