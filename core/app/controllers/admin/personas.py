"""CRUD for response personas and assigning them to conversations."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.session import get_session
from app.models import Conversation, Persona
from app.schemas.admin_agents import PersonaCreate, PersonaListResponse, PersonaResponse, PersonaUpdate
from app.services.agent_service import get_default_persona

router = APIRouter()


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _persona_response(persona: Persona) -> PersonaResponse:
    return PersonaResponse(
        id=persona.id,
        name=persona.name,
        style_prompt=persona.style_prompt,
        is_default=persona.is_default,
        created_at=persona.created_at,
        updated_at=persona.updated_at,
    )


@router.get("", response_model=PersonaListResponse)
async def list_personas(session: AsyncSession = Depends(get_session)):
    await get_default_persona(session)
    rows = (
        await session.exec(select(Persona).order_by(Persona.is_default.desc(), Persona.name))
    ).all()
    return PersonaListResponse(items=[_persona_response(row) for row in rows])


@router.post("", response_model=PersonaResponse, status_code=status.HTTP_201_CREATED)
async def create_persona(payload: PersonaCreate, session: AsyncSession = Depends(get_session)):
    persona = Persona(
        name=payload.name.strip(),
        style_prompt=payload.style_prompt,
    )
    if not persona.name:
        raise HTTPException(status_code=422, detail="Persona name is required")
    session.add(persona)
    await session.flush()
    return _persona_response(persona)


@router.put("/{persona_id}", response_model=PersonaResponse)
async def update_persona(
    persona_id: uuid.UUID,
    payload: PersonaUpdate,
    session: AsyncSession = Depends(get_session),
):
    persona = await session.get(Persona, persona_id)
    if persona is None:
        raise HTTPException(status_code=404, detail="Persona not found")
    changes = payload.model_dump(exclude_none=True)
    if "name" in changes:
        name = changes.pop("name").strip()
        if not name:
            raise HTTPException(status_code=422, detail="Persona name is required")
        persona.name = name
    for field, value in changes.items():
        setattr(persona, field, value)
    persona.updated_at = _utcnow_naive()
    session.add(persona)
    return _persona_response(persona)


@router.delete("/{persona_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_persona(persona_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    persona = await session.get(Persona, persona_id)
    if persona is None:
        raise HTTPException(status_code=404, detail="Persona not found")

    remaining = (
        await session.exec(
            select(Persona)
            .where(Persona.id != persona.id)
            .order_by(Persona.is_default.desc(), Persona.created_at, Persona.name)
        )
    ).all()
    if not remaining:
        raise HTTPException(
            status_code=409,
            detail="Create another persona before deleting the last persona.",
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
            select(Conversation).where(Conversation.persona_id == persona.id)
        )
    ).all()
    for conversation in conversations:
        conversation.persona_id = fallback.id
        conversation.updated_at = now
        session.add(conversation)

    # Persist reassignment and default promotion before deleting the referenced row.
    await session.flush()
    await session.delete(persona)
