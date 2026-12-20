"""Request and response models (Pydantic)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator


def _as_utc(value: datetime) -> datetime:
    # SQLite drops the timezone. Times are stored in UTC, so mark them as UTC.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


UTCDateTime = Annotated[datetime, AfterValidator(_as_utc)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- auth -----------------------------------------------------------------------


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Name is required.")
        return v.strip()


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORM):
    id: int
    email: str
    name: str
    is_demo: bool
    created_at: UTCDateTime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- documents & collections -------------------------------------------------------


class CollectionRef(ORM):
    id: int
    name: str


class DocumentOut(ORM):
    id: str
    filename: str
    file_type: str
    size_bytes: int
    version: int
    status: str
    error: str | None
    title: str | None
    num_pages: int | None
    num_chunks: int
    num_words: int
    chunk_strategy: str | None
    created_at: UTCDateTime
    updated_at: UTCDateTime
    indexed_at: UTCDateTime | None
    collections: list[CollectionRef] = []


class UploadOut(BaseModel):
    document: DocumentOut
    outcome: Literal["created", "updated", "duplicate"]


class ChunkOut(ORM):
    id: str
    chunk_index: int
    text: str
    page_start: int | None
    page_end: int | None
    section: str | None
    n_words: int


class CollectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Name is required.")
        return v.strip()


class CollectionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class CollectionOut(BaseModel):
    id: int
    name: str
    description: str
    document_count: int
    indexed_count: int
    created_at: UTCDateTime
    updated_at: UTCDateTime


class CollectionDetail(CollectionOut):
    documents: list[DocumentOut]


class CollectionDocumentsIn(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=200)


# --- search & chat ----------------------------------------------------------------------


class ScopeIn(BaseModel):
    """Which documents to search. Empty means all of the user's ready documents."""

    document_ids: list[str] | None = Field(default=None, max_length=200)
    collection_ids: list[int] | None = Field(default=None, max_length=100)


class SearchIn(ScopeIn):
    query: str = Field(min_length=1, max_length=1000)
    mode: Literal["hybrid", "dense", "bm25"] = "hybrid"
    rerank: bool = True
    limit: int = Field(default=10, ge=1, le=50)


class SearchOut(BaseModel):
    results: list[dict[str, Any]]
    diagnostics: dict[str, Any]
    warnings: list[str]


class MessageOut(ORM):
    id: int
    role: str
    content: str
    mode: str | None
    citations: list[dict[str, Any]]
    meta: dict[str, Any]
    created_at: UTCDateTime


class ConversationOut(ORM):
    id: str
    title: str
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ChatIn(ScopeIn):
    content: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None


class ChatOut(BaseModel):
    conversation: ConversationOut
    user_message: MessageOut
    assistant_message: MessageOut


# --- analysis -----------------------------------------------------------------------------


class SummarizeIn(BaseModel):
    document_id: str
    kind: Literal["summary", "key_points"] = "summary"


class CompareIn(BaseModel):
    document_ids: list[str] = Field(min_length=2, max_length=4)
    focus: str | None = Field(default=None, max_length=300)


class ExtractIn(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=20)
    fields: list[str] = Field(min_length=1, max_length=12)


class AnalysisOut(BaseModel):
    content: str
    mode: str
    citations: list[dict[str, Any]]
    warnings: list[str]
    meta: dict[str, Any]
    fields: list[dict[str, Any]] | None = None


# --- dashboard ------------------------------------------------------------------------------


class ActivityOut(ORM):
    id: int
    kind: str
    message: str
    created_at: UTCDateTime


class DashboardOut(BaseModel):
    stats: dict[str, int]
    recent_documents: list[DocumentOut]
    activity: list[ActivityOut]
