"""FAQ entries — the Q&A knowledge base, pgvector-backed (ARCHITECTURE §8).

Module-contributed table: it lives with the module, not in app/models/.
The vector width comes from EMBEDDING_DIM (.env, provision-time — ADR-001).
"""

import uuid
from datetime import datetime, timezone
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, ForeignKey, Index, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.core.config import settings


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class FaqEntry(SQLModel, table=True):
    """One Q&A pair of the knowledge base (atomic — no chunking)."""

    __tablename__ = "faq_entries"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    question: str = Field(nullable=False, description="The question (also what gets embedded)")
    answer: str = Field(nullable=False, description="The grounded answer the agent relays")

    tags: list[str] = Field(
        default_factory=list,
        sa_column=Column("tags", JSONB, nullable=False, server_default="[]"),
    )

    # Nullable: an embeddings outage must never block the CRUD — the
    # "re-embed all" admin action backfills.
    embedding: Any = Field(
        default=None,
        sa_column=Column("embedding", Vector(settings.embedding_dim), nullable=True),
    )

    created_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)
    updated_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)


class FaqExtractionJob(SQLModel, table=True):
    """One in-process extraction run over selected HALA conversations."""

    __tablename__ = "faq_extraction_jobs"
    __table_args__ = (Index("ix_faq_extraction_jobs_created_at", "created_at"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    channel_instance_id: uuid.UUID = Field(nullable=False, index=True)
    target_language: str = Field(max_length=16, nullable=False)
    conversation_ids: list[str] = Field(
        default_factory=list,
        sa_column=Column("conversation_ids", JSONB, nullable=False, server_default="[]"),
    )
    status: str = Field(default="pending", max_length=20, nullable=False, index=True)
    total_conversations: int = Field(default=0, nullable=False)
    processed_conversations: int = Field(default=0, nullable=False)
    total_messages: int = Field(default=0, nullable=False)
    processed_messages: int = Field(default=0, nullable=False)
    error_detail: str | None = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)
    updated_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)


class FaqExtractionSuggestion(SQLModel, table=True):
    """Reviewable generated FAQ text with preserved source message IDs."""

    __tablename__ = "faq_extraction_suggestions"
    __table_args__ = (
        Index("ix_faq_extraction_suggestions_job_status", "job_id", "status"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    job_id: uuid.UUID = Field(
        sa_column=Column(
            "job_id",
            Uuid,
            ForeignKey("faq_extraction_jobs.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
    )
    conversation_id: uuid.UUID = Field(nullable=False, index=True)
    category: str = Field(default="general", max_length=120, nullable=False)
    generated_question: str = Field(sa_column=Column("generated_question", Text, nullable=False))
    generated_answer: str = Field(sa_column=Column("generated_answer", Text, nullable=False))
    edited_question: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    edited_answer: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    source_message_ids: list[str] = Field(
        default_factory=list,
        sa_column=Column("source_message_ids", JSONB, nullable=False, server_default="[]"),
    )
    status: str = Field(default="pending", max_length=20, nullable=False, index=True)
    faq_entry_id: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(
            "faq_entry_id",
            Uuid,
            ForeignKey("faq_entries.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    created_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)
    updated_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)


class FaqExtractionBatch(SQLModel, table=True):
    """A chronological message batch checkpoint for restart-safe processing."""

    __tablename__ = "faq_extraction_batches"
    __table_args__ = (
        UniqueConstraint(
            "job_id", "conversation_id", "batch_number", name="uq_faq_extraction_batch"
        ),
        Index("ix_faq_extraction_batches_job_status", "job_id", "status"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    job_id: uuid.UUID = Field(
        sa_column=Column(
            "job_id",
            Uuid,
            ForeignKey("faq_extraction_jobs.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
    )
    conversation_id: uuid.UUID = Field(nullable=False, index=True)
    batch_number: int = Field(nullable=False)
    message_ids: list[str] = Field(
        default_factory=list,
        sa_column=Column("message_ids", JSONB, nullable=False, server_default="[]"),
    )
    status: str = Field(default="processing", max_length=20, nullable=False, index=True)
    error_detail: str | None = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)
    updated_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)
