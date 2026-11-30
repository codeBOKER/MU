"""Persist WhatsApp FAQ extraction jobs and reviewable suggestions.

Revision ID: 010_faq_whatsapp_extraction
Revises: 009_waha_channels
Create Date: 2026-11-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "010_faq_whatsapp_extraction"
down_revision: Union[str, Sequence[str], None] = "009_waha_channels"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "faq_extraction_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("channel_instance_id", sa.Uuid(), nullable=False),
        sa.Column("target_language", sa.String(length=16), nullable=False),
        sa.Column(
            "conversation_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("total_conversations", sa.Integer(), nullable=False),
        sa.Column("processed_conversations", sa.Integer(), nullable=False),
        sa.Column("total_messages", sa.Integer(), nullable=False),
        sa.Column("processed_messages", sa.Integer(), nullable=False),
        sa.Column("error_detail", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_faq_extraction_jobs_channel_instance_id",
        "faq_extraction_jobs",
        ["channel_instance_id"],
    )
    op.create_index(
        "ix_faq_extraction_jobs_status", "faq_extraction_jobs", ["status"]
    )
    op.create_index(
        "ix_faq_extraction_jobs_created_at", "faq_extraction_jobs", ["created_at"]
    )

    op.create_table(
        "faq_extraction_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("batch_number", sa.Integer(), nullable=False),
        sa.Column(
            "message_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error_detail", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"], ["faq_extraction_jobs.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "job_id", "conversation_id", "batch_number", name="uq_faq_extraction_batch"
        ),
    )
    op.create_index(
        "ix_faq_extraction_batches_job_id",
        "faq_extraction_batches",
        ["job_id"],
    )
    op.create_index(
        "ix_faq_extraction_batches_conversation_id",
        "faq_extraction_batches",
        ["conversation_id"],
    )
    op.create_index(
        "ix_faq_extraction_batches_status",
        "faq_extraction_batches",
        ["status"],
    )
    op.create_index(
        "ix_faq_extraction_batches_job_status",
        "faq_extraction_batches",
        ["job_id", "status"],
    )

    op.create_table(
        "faq_extraction_suggestions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("generated_question", sa.Text(), nullable=False),
        sa.Column("generated_answer", sa.Text(), nullable=False),
        sa.Column("edited_question", sa.Text(), nullable=True),
        sa.Column("edited_answer", sa.Text(), nullable=True),
        sa.Column(
            "source_message_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("faq_entry_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["faq_entry_id"], ["faq_entries.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["faq_extraction_jobs.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_faq_extraction_suggestions_job_id",
        "faq_extraction_suggestions",
        ["job_id"],
    )
    op.create_index(
        "ix_faq_extraction_suggestions_conversation_id",
        "faq_extraction_suggestions",
        ["conversation_id"],
    )
    op.create_index(
        "ix_faq_extraction_suggestions_status",
        "faq_extraction_suggestions",
        ["status"],
    )
    op.create_index(
        "ix_faq_extraction_suggestions_job_status",
        "faq_extraction_suggestions",
        ["job_id", "status"],
    )


def downgrade() -> None:
    op.drop_table("faq_extraction_suggestions")
    op.drop_table("faq_extraction_batches")
    op.drop_table("faq_extraction_jobs")
