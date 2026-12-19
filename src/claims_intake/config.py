"""Central configuration for the Claims Intake platform.

All runtime settings load from environment variables (prefixed ``CLAIMS_``) or a
``.env`` file at the project root. Nothing here requires network access or secrets
to run Phase 1.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root = two levels up from this file (src/claims_intake/config.py -> project root)
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_prefix="CLAIMS_",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- storage ---
    db_path: Path = Field(default=Path("data/db/claims_intake.db"))
    dataset_dir: Path = Field(default=Path("data/raw/dataset_pack"))

    # --- AI backend (Phase 4; harmless defaults for Phase 1) ---
    ai_backend: str = Field(default="template")  # template | groq | gemini | ollama
    # Groq (OpenAI-compatible, free tier, no card)
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # Gemini (Google Gen AI SDK)
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_embed_model: str = "text-embedding-004"
    # OpenAI / Ollama (optional alternates)
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    ollama_model: str = "llama3.2"
    ollama_host: str = "http://localhost:11434"
    # embeddings backend for retrieval (Step 20): local | minilm | gemini
    embed_backend: str = Field(default="local")
    embed_dim: int = 512                          # dimension of the local hashing embedder
    minilm_model: str = "all-MiniLM-L6-v2"        # sentence-transformers model for embed_backend=minilm

    # --- ops ---
    log_level: str = "INFO"

    # --- API security (Step 30). Off by default (single-reviewer prototype). ---
    api_key: str | None = None                    # if set, endpoints require X-API-Key header
    cors_origins: str = "*"                        # comma-separated allowed origins

    # -- resolved absolute paths --
    @property
    def db_path_abs(self) -> Path:
        p = self.db_path
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def dataset_dir_abs(self) -> Path:
        p = self.dataset_dir
        return p if p.is_absolute() else PROJECT_ROOT / p


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
