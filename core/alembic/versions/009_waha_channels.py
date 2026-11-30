"""Managed WAHA runtime and multi-account channel records.

Revision ID: 009_waha_channels
Revises: 008_knowledge_documents
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "009_waha_channels"
down_revision: Union[str, Sequence[str], None] = "008_knowledge_documents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "waha_runtime",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("api_key", sa.String(length=128), nullable=False),
        sa.Column("webhook_secret", sa.String(length=128), nullable=False),
        sa.Column("base_url", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "waha_channels",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.String(length=80), nullable=False),
        sa.Column("creation_key", sa.String(length=128), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="STOPPED", nullable=False),
        sa.Column("me", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("last_connected_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id"),
        sa.UniqueConstraint("creation_key"),
    )
    op.create_index("ix_waha_channels_status", "waha_channels", ["status"])
    op.create_index("ix_waha_channels_is_deleted", "waha_channels", ["is_deleted"])

    op.drop_constraint("uq_contacts_channel_external_id", "contacts", type_="unique")
    op.add_column(
        "contacts",
        sa.Column("channel_instance_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_contacts_channel_instance_id_waha_channels",
        "contacts",
        "waha_channels",
        ["channel_instance_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_contacts_channel_instance_id", "contacts", ["channel_instance_id"])
    op.create_index(
        "uq_contacts_channel_external_id_no_instance",
        "contacts",
        ["channel", "external_id"],
        unique=True,
        postgresql_where=sa.text("channel_instance_id IS NULL"),
    )
    op.create_index(
        "uq_contacts_channel_external_id_instance",
        "contacts",
        ["channel", "external_id", "channel_instance_id"],
        unique=True,
        postgresql_where=sa.text("channel_instance_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_contacts_channel_external_id_instance", table_name="contacts")
    op.drop_index("uq_contacts_channel_external_id_no_instance", table_name="contacts")
    op.drop_index("ix_contacts_channel_instance_id", table_name="contacts")
    op.drop_constraint(
        "fk_contacts_channel_instance_id_waha_channels", "contacts", type_="foreignkey"
    )
    op.drop_column("contacts", "channel_instance_id")
    op.create_unique_constraint(
        "uq_contacts_channel_external_id", "contacts", ["channel", "external_id"]
    )
    op.drop_index("ix_waha_channels_is_deleted", table_name="waha_channels")
    op.drop_index("ix_waha_channels_status", table_name="waha_channels")
    op.drop_table("waha_channels")
    op.drop_table("waha_runtime")
