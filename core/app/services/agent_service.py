"""Persistence helpers for named agents and personas."""

from datetime import datetime, timezone
import uuid

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Agent, AgentConfig, Conversation, Persona


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def get_default_agent(session: AsyncSession) -> Agent:
    result = await session.exec(select(Agent).where(Agent.is_default.is_(True)).limit(1))
    agent = result.first()
    if agent is not None:
        return agent

    # create_all based environments and freshly bootstrapped deployments may
    # not have run data migrations. Carry the old singleton's tool setup over.
    legacy = (await session.exec(select(AgentConfig).limit(1))).first()
    agent = Agent(
        name="Default agent",
        instructions="",
        enabled_tools=dict(legacy.enabled_tools or {}) if legacy else {},
        tool_config=dict(legacy.tool_config or {}) if legacy else {},
        is_default=True,
    )
    session.add(agent)
    await session.flush()
    return agent


async def get_default_persona(session: AsyncSession) -> Persona:
    result = await session.exec(
        select(Persona).where(Persona.is_default.is_(True)).limit(1)
    )
    persona = result.first()
    if persona is not None:
        return persona

    legacy = (await session.exec(select(AgentConfig).limit(1))).first()
    persona = Persona(
        name="Default persona",
        # Preserve a legacy prompt in create_all based environments.
        style_prompt=legacy.system_prompt if legacy else "",
        is_default=True,
    )
    session.add(persona)
    await session.flush()
    return persona


async def resolve_turn_setup(
    session: AsyncSession, conversation: Conversation
) -> tuple[Agent, Persona]:
    persona = (
        await session.get(Persona, conversation.persona_id)
        if conversation.persona_id
        else None
    )
    if persona is None:
        persona = await get_default_persona(session)
        conversation.persona_id = persona.id
        session.add(conversation)

    agent = (
        await session.get(Agent, conversation.agent_id)
        if conversation.agent_id
        else None
    )
    if agent is None:
        agent = await get_default_agent(session)
        conversation.agent_id = agent.id
        session.add(conversation)
    return agent, persona


async def get_contact_setup(
    session: AsyncSession, conversation: Conversation | None
) -> tuple[Agent, Persona]:
    if conversation is None or conversation.persona_id is None:
        persona = await get_default_persona(session)
    else:
        persona = await session.get(Persona, conversation.persona_id)
        if persona is None:
            persona = await get_default_persona(session)

    agent = (
        await session.get(Agent, conversation.agent_id)
        if conversation and conversation.agent_id
        else None
    )
    if agent is None:
        agent = await get_default_agent(session)
    return agent, persona


async def set_conversation_persona(
    session: AsyncSession, conversation: Conversation, persona_id: uuid.UUID
) -> Persona | None:
    persona = await session.get(Persona, persona_id)
    if persona is None:
        return None
    conversation.persona_id = persona.id
    conversation.updated_at = _utcnow_naive()
    session.add(conversation)
    return persona


async def set_conversation_agent(
    session: AsyncSession, conversation: Conversation, agent_id: uuid.UUID
) -> Agent | None:
    agent = await session.get(Agent, agent_id)
    if agent is None:
        return None
    conversation.agent_id = agent.id
    conversation.updated_at = _utcnow_naive()
    session.add(conversation)
    return agent
