"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration.

    Environment variables are case-insensitive and take precedence over .env.
    List values such as CORS_ORIGINS must be valid JSON, for example:
    CORS_ORIGINS='["http://localhost:3000"]'.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Hackathon API"
    app_version: str = "0.1.0"
    app_env: Literal["local", "test", "docker", "production"] = "local"
    debug: bool = False
    log_level: str = "INFO"

    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite+aiosqlite:///./app.db"
    auto_create_tables: bool = True
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    # Shared API key for programmatic access. Empty disables authentication
    # (acceptable for loopback-only development); production requires it.
    api_key: str | None = None
    # Per-client request budget per minute; 0 disables rate limiting.
    rate_limit_per_minute: int = Field(default=120, ge=0, le=10000)

    # Knowledge base and document processing.
    knowledge_dir: Path = Path("./knowledge")
    mineru_api_url: str | None = "http://localhost:8001"
    mineru_api_key: str | None = None
    mineru_tier: str | None = None
    mineru_timeout_seconds: float = 900.0
    mineru_poll_interval_seconds: float = 2.0
    knowledge_chunk_size: int = Field(default=1200, ge=200, le=8000)
    knowledge_chunk_overlap: int = Field(default=200, ge=0, le=2000)
    knowledge_max_upload_bytes: int = Field(
        default=50 * 1024 * 1024,
        ge=1024,
        le=500 * 1024 * 1024,
    )

    # S3-compatible object storage (SeaweedFS in Docker Compose).
    s3_enabled: bool = False
    s3_endpoint_url: str | None = "http://localhost:8333"
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_bucket: str = "corporate-rag"
    s3_region: str = "us-east-1"

    # Retrieval-augmented generation.
    rag_top_k: int = Field(default=8, ge=1, le=30)
    rag_max_chunks_per_document: int = Field(default=3, ge=1, le=10)
    rag_min_score: float = Field(default=0.01, ge=0.0)

    # Hybrid vector search: query and chunk embeddings stored in Qdrant.
    vector_search_enabled: bool = True
    qdrant_url: str | None = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "knowledge_chunks"

    # Embedding backend for the semantic stage: "api" uses an
    # OpenAI-compatible endpoint, "local" a deterministic hashing embedder,
    # "auto" prefers the API and falls back to local, "off" disables it.
    embeddings_provider: Literal["auto", "api", "local", "off"] = "auto"
    embeddings_base_url: str | None = None
    embeddings_api_key: str | None = None
    embeddings_model: str | None = None
    embeddings_dim: int = Field(default=384, ge=64, le=4096)
    embeddings_timeout_seconds: float = Field(default=30.0, gt=0)

    # Reranking of the fused hybrid candidate pool.
    rag_reranker: Literal["none", "heuristic", "llm"] = "heuristic"
    rag_rerank_candidates: int = Field(default=20, ge=1, le=100)
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str | None = None
    llm_timeout_seconds: float = Field(default=60.0, gt=0)
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=1200, ge=128, le=8192)

    # Automated batch evaluation of the RAG system.
    evaluation_team_name: str = "team"
    evaluation_question_timeout_seconds: float = Field(default=60.0, gt=0)
    evaluation_run_timeout_seconds: float = Field(default=1800.0, gt=0)
    evaluation_max_questions: int = Field(default=500, ge=1, le=5000)

    @field_validator(
        "mineru_api_url",
        "mineru_api_key",
        "mineru_tier",
        "s3_endpoint_url",
        "s3_access_key",
        "s3_secret_key",
        "llm_base_url",
        "llm_api_key",
        "llm_model",
        "api_key",
        "qdrant_url",
        "qdrant_api_key",
        "embeddings_base_url",
        "embeddings_api_key",
        "embeddings_model",
        mode="before",
    )
    @classmethod
    def blank_to_none(cls, value: object) -> object:
        """Treat empty environment values the same as missing ones."""
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @model_validator(mode="after")
    def validate_chunking(self) -> "Settings":
        if self.knowledge_chunk_overlap >= self.knowledge_chunk_size:
            raise ValueError("KNOWLEDGE_CHUNK_OVERLAP must be smaller than KNOWLEDGE_CHUNK_SIZE")
        if self.s3_enabled:
            missing = [
                name
                for name, value in (
                    ("S3_ENDPOINT_URL", self.s3_endpoint_url),
                    ("S3_ACCESS_KEY", self.s3_access_key),
                    ("S3_SECRET_KEY", self.s3_secret_key),
                    ("S3_BUCKET", self.s3_bucket),
                )
                if not value
            ]
            if missing:
                raise ValueError(f"Missing S3 settings: {', '.join(missing)}")
        return self

    @model_validator(mode="after")
    def validate_security(self) -> "Settings":
        """Enforce baseline web security posture."""
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS must list explicit origins; '*' is not allowed")
        if self.debug and self.app_env not in ("local", "test"):
            self.debug = False
        if self.app_env == "production" and not self.api_key:
            raise ValueError("API_KEY is required when APP_ENV is 'production'")
        if self.embeddings_provider == "api" and not (
            self.embeddings_base_url and self.embeddings_model
        ):
            raise ValueError(
                "EMBEDDINGS_BASE_URL and EMBEDDINGS_MODEL are required "
                "when EMBEDDINGS_PROVIDER is 'api'"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance."""
    return Settings()


settings = get_settings()
