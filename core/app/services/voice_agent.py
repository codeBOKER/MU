"""LiveKit worker for Gemini Live WhatsApp calls (Cloud API)."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any
import uuid

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    RunContext,
    cli,
    function_tool,
    llm,
)
from livekit.plugins import google
from pydantic import ValidationError
from sqlalchemy import select
from google.genai import types as genai_types

from app.core import llm as llm_config
from app.core.config import settings
from app.db.session import async_session_factory
from app.models import Agent as AgentModel
from app.models import Conversation, Message
from app.modules import registry
from app.schemas.ingest import ContactPayload
from app.services import agent_service, ingest_service
from app.services.agent_config_service import tool_enabled
from app.services.agent_context import TurnContext

logger = logging.getLogger(__name__)
server = AgentServer()


def _history_text(rows: list[Message]) -> str:
    lines = []
    for message in reversed(rows):
        text = (message.text or "").strip()
        if text:
            if len(text) > 1000:
                text = text[:997] + "..."
            speaker = "Caller" if message.direction == "in" else "Assistant"
            lines.append(f"{speaker}: {text}")
    return "\n".join(lines)


def _voice_instructions(agent: AgentModel, persona, rows: list[Message]) -> str:
    parts = [
        "You are the voice assistant for this WhatsApp business. Speak naturally and keep responses concise.",
        "Support English, Arabic, and Spanish. Detect the caller's language from their speech, reply in that language, and switch immediately if they switch languages. For Arabic, use the caller's dialect when clear; otherwise use Modern Standard Arabic.",
        "This is a live spoken call. Avoid markdown, long lists, and saying that you are transcribing. Ask one short clarification question when needed.",
        "Use the available function tools when they are relevant. Never claim a tool action succeeded unless its result confirms it.",
    ]
    if agent.instructions.strip():
        parts.append(f"Business agent instructions:\n{agent.instructions.strip()}")
    if persona.style_prompt.strip():
        parts.append(f"Speaking style:\n{persona.style_prompt.strip()}")
    history = _history_text(rows)
    if history:
        parts.append(f"Recent conversation history:\n{history}")
    return "\n\n".join(parts)


def _clean_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Drop Pydantic metadata that is not part of a function parameter schema."""
    return {
        key: value
        for key, value in schema.items()
        if key not in {"title", "$defs", "definitions"}
    }


def _make_live_tools(
    agent: AgentModel,
    contact_id: uuid.UUID,
    conversation_id: uuid.UUID,
    external_id: str,
) -> list[Any]:
    registry.discover()
    result = []
    for app_tool in registry.get_tools():
        if not tool_enabled(agent, app_tool.name):
            continue

        schema_model = app_tool.tool_call_schema
        parameters = _clean_schema(schema_model.model_json_schema())
        raw_schema = {
            "type": "function",
            "name": app_tool.name,
            "description": app_tool.description or app_tool.name,
            "parameters": parameters,
        }

        def build_handler(selected_tool, argument_schema):
            async def invoke_tool(
                raw_arguments: dict[str, Any], context: RunContext
            ) -> str:
                async with async_session_factory() as db:
                    try:
                        await ingest_service.acquire_turn_lock(
                            db, "whatsapp", external_id
                        )
                        active_agent = await db.get(AgentModel, agent.id)
                        conversation = await db.get(Conversation, conversation_id)
                        if active_agent is None or conversation is None:
                            raise RuntimeError(
                                "The call's conversation is no longer available"
                            )
                        if not tool_enabled(active_agent, selected_tool.name):
                            raise PermissionError(
                                f"The {selected_tool.name} tool was disabled during this call"
                            )
                        if (
                            conversation.mode == "human"
                            and selected_tool.name != "human_handoff"
                        ):
                            raise PermissionError(
                                "A human now owns this conversation"
                            )

                        turn_context = TurnContext(
                            session=db,
                            contact_id=contact_id,
                            conversation_id=conversation_id,
                            config=active_agent,
                        )
                        runtime = SimpleNamespace(context=turn_context)
                        if selected_tool.coroutine is None:
                            raise RuntimeError(
                                f"Tool {selected_tool.name} is not asynchronous"
                            )
                        arguments = argument_schema.model_validate(
                            raw_arguments
                        ).model_dump()
                        answer = await selected_tool.coroutine(**arguments, runtime=runtime)
                        await db.commit()
                        return str(answer)
                    except Exception:
                        await db.rollback()
                        logger.exception(
                            "Voice call tool %s failed for conversation %s",
                            selected_tool.name,
                            conversation_id,
                        )
                        return (
                            f"The {selected_tool.name} tool could not complete this request. "
                            "Apologize briefly and continue without claiming success."
                        )

            return invoke_tool

        result.append(
            function_tool(
                build_handler(app_tool, schema_model),
                raw_schema=raw_schema,
            )
        )
    return result


def _realtime_model(entries: list[dict[str, str]]):
    models = []
    profile_by_model_id = {}
    for entry in entries:
        model = google.realtime.RealtimeModel(
            model=entry["model"],
            api_key=entry["api_key"],
            voice="Puck",
            input_audio_transcription=genai_types.AudioTranscriptionConfig(),
            output_audio_transcription=genai_types.AudioTranscriptionConfig(),
            tool_behavior="BLOCKING",
        )
        models.append(model)
        profile_by_model_id[id(model)] = entry["profile"]
    if len(models) == 1:
        return models[0], {}
    return llm.RealtimeModelFallbackAdapter(models, cooldown=60), profile_by_model_id


async def _load_call_context(metadata: dict[str, Any]):
    call_id = str(metadata["call_id"])
    contact_payload = ContactPayload.model_validate(metadata["contact"])
    async with async_session_factory() as db:
        await ingest_service.acquire_turn_lock(
            db, "whatsapp", contact_payload.external_id
        )
        contact = await ingest_service.upsert_contact(db, "whatsapp", contact_payload)
        conversation = await ingest_service.get_or_create_conversation(db, contact.id)
        agent, persona = await agent_service.resolve_turn_setup(db, conversation)
        if conversation.mode == "human":
            await db.commit()
            return None
        result = await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc())
            .limit(min(max(settings.history_limit, 0), 8))
        )
        history = list(result.scalars().all())
        snapshot = {
            "contact_id": contact.id,
            "conversation_id": conversation.id,
            "external_id": contact_payload.external_id,
            "agent": agent,
            "persona": persona,
            "history": history,
        }
        await db.commit()
    logger.info(
        "Prepared WhatsApp call %s for contact %s / conversation %s",
        call_id,
        snapshot["contact_id"],
        snapshot["conversation_id"],
    )
    return snapshot


def _persist_conversation_item(
    *, conversation_id: uuid.UUID, call_id: str, item: Any, created_at: float
) -> None:
    if getattr(item, "type", None) != "message":
        return
    direction = {"user": "in", "assistant": "out"}.get(
        getattr(item, "role", "")
    )
    text = (getattr(item, "text_content", None) or "").strip()
    if direction is None or not text:
        return

    async def persist() -> None:
        async with async_session_factory() as db:
            row = Message(
                conversation_id=conversation_id,
                direction=direction,
                type="text",
                text=text,
                meta={"source": "voice_call", "call_id": call_id},
                created_at=datetime.fromtimestamp(created_at, tz=timezone.utc).replace(
                    tzinfo=None
                ),
                # Voice call turns are already handled live, so keep them out
                # of the deferred text-message coalescer.
                processed_at=datetime.now(timezone.utc).replace(tzinfo=None)
                if direction == "in"
                else None,
            )
            db.add(row)
            await db.commit()

    task = asyncio.create_task(persist())
    _transcript_tasks.add(task)

    def on_done(completed: asyncio.Task) -> None:
        _transcript_tasks.discard(completed)
        if completed.cancelled():
            return
        if error := completed.exception():
            logger.error("Could not persist WhatsApp call transcript", exc_info=error)

    task.add_done_callback(on_done)


_transcript_tasks: set[asyncio.Task] = set()


@server.rtc_session(agent_name=settings.livekit_agent_name)
async def whatsapp_voice_call(ctx: JobContext) -> None:
    session = None
    try:
        metadata = json.loads(ctx.job.metadata or "{}")
        call_id = str(metadata["call_id"])
        call_context = await _load_call_context(metadata)
        if call_context is None:
            logger.info("Call %s was not answered because the thread is in human mode", call_id)
            return

        entries = llm_config.live_model_entries()
        if not entries:
            raise RuntimeError(
                "No Gemini Live models are configured. Add live_models to a Gemini profile."
            )

        agent_model = call_context["agent"]
        conversation_id = call_context["conversation_id"]
        contact_id = call_context["contact_id"]
        tools = _make_live_tools(
            agent_model,
            contact_id,
            conversation_id,
            call_context["external_id"],
        )
        instructions = _voice_instructions(
            agent_model,
            call_context["persona"],
            call_context["history"],
        )
        realtime, profile_by_model_id = _realtime_model(entries)
        if profile_by_model_id:
            @realtime.on("realtime_availability_changed")
            def on_realtime_availability_changed(event) -> None:
                model_profile = profile_by_model_id.get(id(event.realtime_model), "unknown")
                logger.warning(
                    "Gemini Live profile %s availability changed to %s",
                    model_profile,
                    event.available,
                )

        session = AgentSession(llm=realtime, max_tool_steps=3)
        session_closed = asyncio.Event()

        @session.on("conversation_item_added")
        def on_conversation_item_added(event) -> None:
            _persist_conversation_item(
                conversation_id=conversation_id,
                call_id=call_id,
                item=event.item,
                created_at=event.created_at,
            )

        @session.on("close")
        def on_session_close(_event) -> None:
            session_closed.set()

        def mark_disconnected(*_args) -> None:
            session_closed.set()

        ctx.room.on("disconnected", mark_disconnected)
        await session.start(
            room=ctx.room,
            agent=Agent(instructions=instructions, tools=tools),
        )
        logger.info(
            "WhatsApp voice call %s started with %d Gemini Live account(s)",
            call_id,
            len(entries),
        )
        await session.generate_reply(
            instructions=(
                "Greet the caller briefly in the language they are using and ask how you can help. "
                "If they have already started speaking, respond to what they said instead. "
                "If no language is clear yet, use English and switch immediately when they speak."
            )
        )
        await session_closed.wait()
    except (KeyError, TypeError, ValueError, ValidationError):
        logger.exception("Invalid metadata for incoming WhatsApp live call")
        raise
    except Exception:
        logger.exception("WhatsApp voice call agent failed")
        raise
    finally:
        if session is not None:
            await session.aclose()
        if _transcript_tasks:
            await asyncio.gather(*tuple(_transcript_tasks), return_exceptions=True)


if __name__ == "__main__":
    cli.run_app(server)
