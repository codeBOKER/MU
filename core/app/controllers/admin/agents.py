"""CRUD for agent policies and per-agent tool permissions."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.session import get_session
from app.models import Agent, Conversation
from app.modules import registry
from app.schemas.admin_agents import AgentCreate, AgentListResponse, AgentResponse, AgentUpdate
from app.services.agent_service import get_default_agent

router = APIRouter()


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _registered_tool_names() -> set[str]:
    return {tool.name for tool in registry.get_tools()}


def _config_schemas() -> dict[str, type]:
    schemas: dict[str, type] = {}
    for module in registry.get_modules():
        get_schema = getattr(module, "config_schema", None)
        schema = get_schema() if get_schema is not None else None
        if schema is not None:
            schemas[getattr(module, "config_key", module.name)] = schema
    return schemas


def _validate_tool_values(enabled_tools: dict[str, bool], tool_config: dict[str, dict]) -> None:
    unknown = set(enabled_tools) - _registered_tool_names()
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown tools in enabled_tools: {sorted(unknown)}",
        )
    schemas = _config_schemas()
    for key, value in tool_config.items():
        schema = schemas.get(key)
        if schema is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown tool_config key: '{key}'",
            )
        try:
            schema.model_validate(value)
        except ValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid config for '{key}': {exc.errors()}",
            )


@router.get("", response_model=AgentListResponse)
async def list_agents(session: AsyncSession = Depends(get_session)):
    await get_default_agent(session)
    result = await session.exec(select(Agent).order_by(Agent.is_default.desc(), Agent.name))
    return AgentListResponse(
        items=[AgentResponse.model_validate(agent) for agent in result.all()]
    )


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
async def create_agent(payload: AgentCreate, session: AsyncSession = Depends(get_session)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Agent name is required")
    agent = Agent(name=name, instructions=payload.instructions)
    session.add(agent)
    await session.flush()
    return agent


@router.put("/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: uuid.UUID,
    payload: AgentUpdate,
    session: AsyncSession = Depends(get_session),
):
    agent = await session.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    changes = payload.model_dump(exclude_none=True)
    if "enabled_tools" in changes or "tool_config" in changes:
        _validate_tool_values(
            changes.get("enabled_tools", agent.enabled_tools),
            changes.get("tool_config", agent.tool_config),
        )
    if "name" in changes:
        changes["name"] = changes["name"].strip()
        if not changes["name"]:
            raise HTTPException(status_code=422, detail="Agent name is required")
    for field, value in changes.items():
        setattr(agent, field, value)
    agent.updated_at = _utcnow_naive()
    session.add(agent)
    return agent


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(agent_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    agent = await session.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    remaining = (
        await session.exec(
            select(Agent)
            .where(Agent.id != agent.id)
            .order_by(Agent.is_default.desc(), Agent.created_at, Agent.name)
        )
    ).all()
    if not remaining:
        raise HTTPException(
            status_code=409,
            detail="Create another agent before deleting the last agent.",
        )

    fallback = next((item for item in remaining if item.is_default), remaining[0])
    now = _utcnow_naive()
    for item in remaining:
        is_default = item.id == fallback.id
        if item.is_default != is_default:
            item.is_default = is_default
            item.updated_at = now
            session.add(item)

    conversations = (
        await session.exec(
            select(Conversation).where(Conversation.agent_id == agent.id)
        )
    ).all()
    for conversation in conversations:
        conversation.agent_id = fallback.id
        conversation.updated_at = now
        session.add(conversation)

    # Persist reassignment and default promotion before deleting the referenced row.
    await session.flush()
    await session.delete(agent)
