"""Add reusable knowledge groups scoped to named agents.

Revision ID: 013_agent_knowledge_groups
Revises: 012_independent_agents_personas
Create Date: 2026-12-02
"""
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "013_agent_knowledge_groups"
down_revision: Union[str, Sequence[str], None] = "012_independent_agents_personas"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "knowledge_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_knowledge_groups_name", "knowledge_groups", ["name"])

    op.create_table(
        "knowledge_group_documents",
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["knowledge_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id", "document_id"),
    )
    op.create_index(
        "ix_knowledge_group_documents_document_id",
        "knowledge_group_documents",
        ["document_id"],
    )

    op.create_table(
        "knowledge_group_faq_entries",
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("faq_entry_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["knowledge_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["faq_entry_id"], ["faq_entries.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id", "faq_entry_id"),
    )
    op.create_index(
        "ix_knowledge_group_faq_entries_faq_entry_id",
        "knowledge_group_faq_entries",
        ["faq_entry_id"],
    )

    op.create_table(
        "knowledge_group_agents",
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["knowledge_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id", "agent_id"),
    )
    op.create_index(
        "ix_knowledge_group_agents_agent_id",
        "knowledge_group_agents",
        ["agent_id"],
    )

    bind = op.get_bind()
    agent_id = bind.execute(
        sa.text("SELECT id FROM agents WHERE is_default = true ORDER BY created_at LIMIT 1")
    ).scalar_one_or_none()
    has_knowledge = bind.execute(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM documents) "
            "OR EXISTS (SELECT 1 FROM faq_entries)"
        )
    ).scalar_one()
    if agent_id is not None and has_knowledge:
        group_id = uuid.uuid4()
        bind.execute(
            sa.text(
                "INSERT INTO knowledge_groups (id, name, description, created_at, updated_at) "
                "VALUES (:id, 'Default knowledge', 'Existing knowledge assigned to the default agent.', "
                "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {"id": group_id},
        )
        bind.execute(
            sa.text(
                "INSERT INTO knowledge_group_documents (group_id, document_id) "
                "SELECT :group_id, id FROM documents"
            ),
            {"group_id": group_id},
        )
        bind.execute(
            sa.text(
                "INSERT INTO knowledge_group_faq_entries (group_id, faq_entry_id) "
                "SELECT :group_id, id FROM faq_entries"
            ),
            {"group_id": group_id},
        )
        bind.execute(
            sa.text(
                "INSERT INTO knowledge_group_agents (group_id, agent_id) "
                "VALUES (:group_id, :agent_id)"
            ),
            {"group_id": group_id, "agent_id": agent_id},
        )


def downgrade() -> None:
    op.drop_index("ix_knowledge_group_agents_agent_id", table_name="knowledge_group_agents")
    op.drop_table("knowledge_group_agents")
    op.drop_index(
        "ix_knowledge_group_faq_entries_faq_entry_id",
        table_name="knowledge_group_faq_entries",
    )
    op.drop_table("knowledge_group_faq_entries")
    op.drop_index(
        "ix_knowledge_group_documents_document_id",
        table_name="knowledge_group_documents",
    )
    op.drop_table("knowledge_group_documents")
    op.drop_index("ix_knowledge_groups_name", table_name="knowledge_groups")
    op.drop_table("knowledge_groups")
