"""All settings, read from RAG_* environment variables or a .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RAG_", env_file=".env", extra="ignore")

    # --- Application ------------------------------------------------------
    app_name: str = "DocuMind AI"
    # Set this in production. If empty, a random key is made at start-up,
    # so everyone is logged out on restart.
    secret_key: str = ""
    access_token_minutes: int = Field(60 * 12, gt=0)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    frontend_dist: Path = Path("frontend/dist")
    # Sites allowed to show the app in an iframe. Empty means same origin only.
    # Hugging Face Spaces needs "https://huggingface.co".
    frame_ancestors: list[str] = []

    # --- Storage ----------------------------------------------------------
    raw_dir: Path = Path("data/raw")
    processed_dir: Path = Path("data/processed")
    database_url: str = "sqlite:///data/documind.db"
    # Local Qdrant folder (or ":memory:"). Ignored if qdrant_url is set.
    qdrant_path: str = "data/qdrant"
    qdrant_url: str | None = None
    qdrant_collection: str = "documind_chunks"

    # --- Upload limits ----------------------------------------------------
    max_upload_mb: float = Field(25, gt=0)
    max_docx_uncompressed_mb: float = Field(200, gt=0)

    # --- Embeddings -------------------------------------------------------
    embedding_model: str = "BAAI/bge-base-en-v1.5"
    embedding_dim: int = Field(768, gt=0)  # must match the embedding model
    # BGE v1.5 wants this prefix on queries (not on passages).
    embedding_query_instruction: str = "Represent this sentence for searching relevant passages: "
    embedding_batch_size: int = Field(32, gt=0)

    # --- Reranker ---------------------------------------------------------
    reranker_enabled: bool = True
    reranker_model: str = "BAAI/bge-reranker-base"

    # --- LLM --------------------------------------------------------------
    llm_enabled: bool = True
    # "local" runs llm_model on this machine. "api" sends prompts to an
    # OpenAI-compatible service (Groq by default), for hosts without a GPU.
    llm_provider: Literal["local", "api"] = "local"
    llm_model: str = "Qwen/Qwen2.5-3B-Instruct"
    llm_load_in_4bit: bool = True
    llm_max_new_tokens: int = Field(512, gt=0)
    llm_api_base: str = "https://api.groq.com/openai/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_api_model: str = "openai/gpt-oss-120b"
    llm_api_timeout: float = Field(60, gt=0)

    # "cuda", "cpu", or empty to pick automatically.
    device: str | None = None
    # Load models in the background at start-up, not on first use.
    warmup_models: bool = True

    # --- Chunking ---------------------------------------------------------
    chunk_size: int = Field(200, gt=0, description="Words per chunk")
    chunk_overlap: int = Field(40, ge=0, description="Words shared by consecutive chunks")
    chunk_strategy: Literal["fixed", "sentence", "semantic"] = "sentence"
    semantic_breakpoint_percentile: float = Field(90.0, ge=0, le=100)
    semantic_min_chunk_size: int = Field(50, ge=0)
    semantic_buffer: int = Field(1, ge=0)

    # --- Retrieval --------------------------------------------------------
    dense_top_k: int = Field(30, gt=0)
    bm25_top_k: int = Field(30, gt=0)
    rrf_k: int = Field(60, gt=0)
    rerank_candidates: int = Field(20, gt=0)
    context_passages: int = Field(5, gt=0)
    # Evidence thresholds. On the demo set, relevant passages scored 0.5-0.99
    # and an unanswerable question's best passage scored 0.008.
    # Re-tune these on your own data.
    min_rerank_score: float = Field(0.05, ge=0, le=1)
    min_dense_score: float = Field(0.5, ge=-1.0, le=1.0)
    bm25_k1: float = Field(1.5, gt=0)
    bm25_b: float = Field(0.75, ge=0, le=1)
    top_k: int = Field(4, gt=0)  # only used by the baseline CLI

    # --- Demo -------------------------------------------------------------
    demo_enabled: bool = True
    demo_ttl_hours: int = Field(24, gt=0)
    demo_data_dir: Path = Path("demo_data")

    @property
    def llm_name(self) -> str:
        """The model that actually writes answers, for status and answer details."""
        return self.llm_api_model if self.llm_provider == "api" else self.llm_model


@lru_cache
def get_settings() -> Settings:
    return Settings()
