"""Split prompts into policy/tool agents and response-style personas.

Revision ID: 011_agents_personas
Revises: 010_faq_whatsapp_extraction
Create Date: 2026-12-02
"""
import uuid
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "011_agents_personas"
down_revision: Union[str, Sequence[str], None] = "010_faq_whatsapp_extraction"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_SYSTEM_PROMPT = (
    "You are the company's virtual assistant. You serve customers over chat "
    "in a cordial, clear and concise way. This is a messaging channel: keep "
    "replies short, and format only with light standard Markdown — **bold**, "
    "*italic*, `code`, \"- \" bullets, [label](url) links — never headings "
    "or tables (each channel renders it natively, ADR-007).\n\n"
    "Rules:\n"
    "- Always reply in the user's language.\n"
    "- Use the available tools whenever they help you answer.\n"
    "- If you don't know something, say so honestly; never make up facts.\n"
    "- If the user asks to talk to a person, use the human handoff tool."
)

DEFAULT_AGENT_INSTRUCTIONS = (
    "You are the company's virtual assistant.\n\n"
    "Rules:\n"
    "- Always reply in the user's language.\n"
    "- Use the available tools whenever they help you answer.\n"
    "- If you don't know something, say so honestly; never make up facts.\n"
    "- If the user asks to talk to a person, use the human handoff tool."
)

DEFAULT_PERSONA_STYLE = (
    "You serve customers over chat in a cordial, clear and concise way. "
    "This is a messaging channel: keep replies short, and format only with "
    "light standard Markdown — **bold**, *italic*, `code`, \"- \" bullets, "
    "[label](url) links — never headings or tables (each channel renders "
    "it natively, ADR-007)."
)


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("enabled_tools", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("tool_config", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agents_name", "agents", ["name"])

    op.create_table(
        "personas",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("style_prompt", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_personas_name", "personas", ["name"])
    op.create_index("ix_personas_agent_id", "personas", ["agent_id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    old = op.get_bind().execute(
        sa.text("SELECT system_prompt, enabled_tools, tool_config FROM agent_config LIMIT 1")
    ).first()
    old_prompt = old.system_prompt if old else DEFAULT_SYSTEM_PROMPT
    agent_id = uuid.uuid4()
    persona_id = uuid.uuid4()
    if old_prompt == DEFAULT_SYSTEM_PROMPT:
        instructions = DEFAULT_AGENT_INSTRUCTIONS
        style_prompt = DEFAULT_PERSONA_STYLE
    else:
        # Preserve a customized legacy prompt verbatim as policy text.
        instructions = old_prompt
        style_prompt = ""

    op.bulk_insert(
        sa.table(
            "agents",
            sa.column("id", sa.Uuid()),
            sa.column("name", sa.String()),
            sa.column("instructions", sa.Text()),
            sa.column("enabled_tools", postgresql.JSONB()),
            sa.column("tool_config", postgresql.JSONB()),
            sa.column("is_default", sa.Boolean()),
            sa.column("created_at", sa.DateTime()),
            sa.column("updated_at", sa.DateTime()),
        ),
        [{
            "id": agent_id,
            "name": "Default agent",
            "instructions": instructions,
            "enabled_tools": old.enabled_tools if old else {},
            "tool_config": old.tool_config if old else {},
            "is_default": True,
            "created_at": now,
            "updated_at": now,
        }],
    )
    op.bulk_insert(
        sa.table(
            "personas",
            sa.column("id", sa.Uuid()),
            sa.column("name", sa.String()),
            sa.column("style_prompt", sa.Text()),
            sa.column("agent_id", sa.Uuid()),
            sa.column("is_default", sa.Boolean()),
            sa.column("created_at", sa.DateTime()),
            sa.column("updated_at", sa.DateTime()),
        ),
        [{
            "id": persona_id,
            "name": "Default persona",
            "style_prompt": style_prompt,
            "agent_id": agent_id,
            "is_default": True,
            "created_at": now,
            "updated_at": now,
        }],
    )

    op.add_column("conversations", sa.Column("persona_id", sa.Uuid(), nullable=True))
    op.create_index("ix_conversations_persona_id", "conversations", ["persona_id"])
    op.create_foreign_key(
        "fk_conversations_persona_id_personas",
        "conversations",
        "personas",
        ["persona_id"],
        ["id"],
    )
    op.execute(
        sa.text("UPDATE conversations SET persona_id = :persona_id")
        .bindparams(persona_id=persona_id)
    )


def downgrade() -> None:
    op.drop_constraint("fk_conversations_persona_id_personas", "conversations", type_="foreignkey")
    op.drop_index("ix_conversations_persona_id", table_name="conversations")
    op.drop_column("conversations", "persona_id")
    op.drop_index("ix_personas_agent_id", table_name="personas")
    op.drop_index("ix_personas_name", table_name="personas")
    op.drop_table("personas")
    op.drop_index("ix_agents_name", table_name="agents")
    op.drop_table("agents")
