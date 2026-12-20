"""Shared services, created once at start-up and kept on app.state.ctx."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database.qdrant import VectorStore
from app.services.model_manager import ModelManager

if TYPE_CHECKING:
    from app.services.ingestion import IngestionService
    from app.services.retrieval import RetrievalService


@dataclass
class AppContext:
    settings: Settings
    secret_key: str
    session_factory: sessionmaker
    vector_store: VectorStore
    models: ModelManager
    ingestion: IngestionService = field(init=False)
    retrieval: RetrievalService = field(init=False)
