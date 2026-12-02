"""Select conversation agents and personas independently.

Revision ID: 012_independent_agents_personas
Revises: 011_agents_personas
Create Date: 2026-12-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "012_independent_agents_personas"
down_revision: Union[str, Sequence[str], None] = "011_agents_personas"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("agent_id", sa.Uuid(), nullable=True))
    op.create_index("ix_conversations_agent_id", "conversations", ["agent_id"])

    # Preserve the current pairing for existing conversations while making
    # their future agent and persona choices independent.
    op.execute(
        sa.text(
            "UPDATE conversations AS c SET agent_id = p.agent_id "
            "FROM personas AS p WHERE c.persona_id = p.id"
        )
    )
    op.execute(
        sa.text(
            "UPDATE conversations SET agent_id = "
            "(SELECT id FROM agents WHERE is_default = true LIMIT 1) "
            "WHERE agent_id IS NULL"
        )
    )
    op.create_foreign_key(
        "fk_conversations_agent_id_agents",
        "conversations",
        "agents",
        ["agent_id"],
        ["id"],
    )

    op.drop_constraint("personas_agent_id_fkey", "personas", type_="foreignkey")
    op.drop_index("ix_personas_agent_id", table_name="personas")
    op.drop_column("personas", "agent_id")


def downgrade() -> None:
    op.add_column("personas", sa.Column("agent_id", sa.Uuid(), nullable=True))
    op.create_index("ix_personas_agent_id", "personas", ["agent_id"])
    op.create_foreign_key(
        "fk_personas_agent_id_agents",
        "personas",
        "agents",
        ["agent_id"],
        ["id"],
    )
    op.execute(
        sa.text(
            "UPDATE personas AS p SET agent_id = c.agent_id "
            "FROM conversations AS c "
            "WHERE c.persona_id = p.id AND p.agent_id IS NULL"
        )
    )
    op.execute(
        sa.text(
            "UPDATE personas SET agent_id = "
            "(SELECT id FROM agents WHERE is_default = true LIMIT 1) "
            "WHERE agent_id IS NULL"
        )
    )
    op.alter_column("personas", "agent_id", nullable=False)

    op.drop_constraint("fk_conversations_agent_id_agents", "conversations", type_="foreignkey")
    op.drop_index("ix_conversations_agent_id", table_name="conversations")
    op.drop_column("conversations", "agent_id")
