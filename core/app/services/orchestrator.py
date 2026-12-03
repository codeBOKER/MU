"""Agent orchestrator — the real LangGraph turn (ARCHITECTURE §6, §8).

LangChain v1 `create_agent` gives us the router → ToolNode → respond loop;
HALA supplies the pieces around it:

- system prompt: selected agent policy + persona style + module fragments (ADR-012:
  each module may contribute a block per turn — memory publishes retrieved
  facts, faq can publish its question index)
- history: the conversation's persisted messages (text-only window)
- current message: multimodal content blocks (image/audio) when the
  configured model supports them (app/core/llm_capabilities.py), graceful
  text fallback when it doesn't
- tools: discovered from app/modules/ and filtered by ToolFilterMiddleware;
  ToolErrorMiddleware turns tool crashes into recoverable ToolMessages

`run_turn()` is the seam ingest_service calls — same contract as the
Sprint 1 stub, now with the session (history/memories/tools need the DB).
"""

import logging
from datetime import datetime, timezone

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core import storage
from app.core.config import settings
from app.core.llm_capabilities import ModelCapabilities, resolve_capabilities
from app.models import Agent, Conversation, Message, Persona
from app.modules import registry
from app.schemas.ingest import InboundMessage, OutboundMessage
from app.services import agent_service, transcription
from app.services.agent_context import TurnContext
from app.services.agent_middleware import ToolErrorMiddleware, ToolFilterMiddleware

logger = logging.getLogger(__name__)

# End-user-facing (sent verbatim on errors) → operator-configurable via .env
# (FALLBACK_REPLY). Everything LLM-facing below is English: the system prompt
# rule "reply in the user's language" handles localization.

_agent = None  # built once per process (default model + discovered tools)


def _build_agent(model: BaseChatModel):
    registry.discover()  # idempotent — ensures tools exist outside app startup
    return create_agent(
        model=model,
        tools=registry.get_tools(),
        middleware=[ToolFilterMiddleware(), ToolErrorMiddleware()],
        context_schema=TurnContext,
    )


def _get_agent():
    global _agent
    if _agent is None:
        from app.core.llm import get_chat_model

        _agent = _build_agent(get_chat_model())
    return _agent


# ---------------------------------------------------------------------------
# Prompt assembly
# ---------------------------------------------------------------------------


def _attachments_line(caps: ModelCapabilities) -> str | None:
    """One system line asserting the model's real media senses.

    Persona prompts ("you serve customers over chat") make gemini-2.5 deny
    seeing attached media unless told otherwise — part of the fix measured
    in the live A/B (see get_media_chat_model). Capability-aware so a
    text-only model is never promised senses it lacks.
    """
    if caps.vision and caps.audio:
        what = "see attached images and hear attached voice notes"
    elif caps.vision:
        what = "see attached images"
    elif caps.audio:
        what = "hear attached voice notes"
    else:
        return None
    # The last sentence overrides conversation-history poisoning: once the
    # agent has claimed "I can't see images" a few times (e.g. while media
    # was misconfigured), consistency bias makes it keep refusing media it
    # now receives (1/4 acknowledged vs 4/4 with the override, live A/B
    # against a real poisoned thread).
    return (
        "Attachments: users may attach media to their messages. You receive "
        f"it natively and CAN {what} — use their content directly and never "
        "claim you cannot. If earlier replies in this conversation claimed "
        "you could not see or hear attachments, that limitation no longer "
        "applies."
    )


def _system_message(
    agent: Agent,
    persona: Persona,
    fragments: list[str],
    caps: ModelCapabilities,
) -> SystemMessage:
    """Agent policy + persona style + module fragments (ADR-012) + date."""
    parts = [part for part in (agent.instructions, persona.style_prompt) if part.strip()]
    attachments = _attachments_line(caps)
    if attachments:
        parts.append(attachments)
    parts.extend(fragments)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parts.append(f"Fecha y hora actual: {now}")
    return SystemMessage("\n\n".join(parts))


async def _history_messages(
    session: AsyncSession, conversation_id, limit: int, *, exclude_pending: bool = False
) -> list[HumanMessage | AIMessage]:
    """Last `limit` persisted messages, oldest-first, as chat messages.

    History is text-only (media stays in the current-turn message): old
    media would blow up the token budget for little gain.

    `exclude_pending` (coalesced turn, ADR-008): drop inbound that hasn't been
    processed yet — those ARE the current batch, fed as the turn's input, so
    they must not also appear as history.
    """
    query = select(Message).where(Message.conversation_id == conversation_id)
    if exclude_pending:
        # Keep outbound + already-processed inbound; drop pending inbound.
        query = query.where(
            ~((Message.direction == "in") & (Message.processed_at.is_(None)))
        )
    result = await session.exec(query.order_by(Message.created_at.desc()).limit(limit))
    rows = list(result.all())[::-1]

    history: list[HumanMessage | AIMessage] = []
    for m in rows:
        text = m.text or f"[{m.type}]"
        history.append(HumanMessage(text) if m.direction == "in" else AIMessage(text))
    return history


def _parse_data_uri(uri: str | None) -> tuple[str, str] | None:
    """'data:<mime>;base64,<payload>' → (mime, payload). None if not a data URI."""
    if not uri or not uri.startswith("data:"):
        return None
    header, sep, payload = uri.partition(",")
    if not sep or not payload:
        return None
    mime = header[5:].split(";")[0] or "application/octet-stream"
    return mime, payload


def _active_model_label(*, voice: bool = False, vision: bool = False) -> str:
    """Human-readable active model identity for diagnostic logs."""
    from app.core import llm

    if llm.has_provider_config():
        try:
            provider, model = (
                llm.vision_model_identity()
                if vision
                else llm.model_identity(voice=voice)
            )
            return f"{provider}:{model}"
        except Exception:
            pass
    return f"{settings.llm_provider}:{settings.llm_model}"


def _current_message(
    inbound: InboundMessage, caps: ModelCapabilities, *, voice_route: bool = False
) -> HumanMessage:
    """The inbound message as the model should see it (multimodal when possible)."""
    media = _parse_data_uri(inbound.media_url)

    if inbound.type == "image":
        if caps.vision and media:
            mime, b64 = media
            caption = (
                f'The user sent an image with the message: "{inbound.text}". '
                if inbound.text
                else "The user sent an image. "
            )
            # Media block FIRST, text after — Google's documented order for
            # single-media prompts. With tools bound, gemini-2.5 refused to
            # "see" images almost every time in the text-first order (0/6 vs
            # 6/6 in an A/B against the live API).
            return HumanMessage(
                content=[
                    {"type": "image", "base64": b64, "mime_type": mime},
                    {
                        "type": "text",
                        "text": caption + "Look at it and respond naturally.",
                    },
                ]
            )
        reason = "lacks vision" if not caps.vision else "has no media data"
        logger.warning(
            "Image received but model '%s' %s — text fallback",
            _active_model_label(voice=voice_route, vision=True),
            reason,
        )
        return HumanMessage(
            inbound.text
            or "[The user sent an image you cannot see. Ask them to describe it in text.]"
        )

    if inbound.type == "audio":
        if caps.audio and media:
            mime, b64 = media
            # Same media-first ordering as the image branch (see above).
            return HumanMessage(
                content=[
                    {"type": "audio", "base64": b64, "mime_type": mime},
                    {
                        "type": "text",
                        "text": (
                            "The user sent a voice message. Listen to it and respond "
                            "to its content naturally. Do NOT say you transcribed it."
                        ),
                    },
                ]
            )
        if inbound.text:
            # STT transcribed it upstream (ADR-010), or a rare audio caption.
            # Render it as a voice-message turn — no audio block, the model
            # can't take one; the transcript IS the content.
            return HumanMessage(
                f'The user sent a voice message. Transcript: "{inbound.text}". '
                "Respond to its content naturally. Do NOT say you transcribed it."
            )
        reason = "lacks audio input" if not caps.audio else "has no media data"
        logger.warning(
            "Audio received but model '%s' %s — text fallback",
            _active_model_label(voice=voice_route),
            reason,
        )
        return HumanMessage(
            "[The user sent a voice message you cannot listen to. "
            "Kindly ask them to write it as text.]"
        )

    # text / button / anything else the gateway normalized to text
    return HumanMessage(inbound.text or f"[{inbound.type}]")


def _has_media_blocks(message: HumanMessage) -> bool:
    """True when the turn's current message carries an image/audio block."""
    return isinstance(message.content, list) and any(
        isinstance(b, dict) and b.get("type") in ("image", "audio")
        for b in message.content
    )


def _extract_text(message) -> str:
    """Final answer text (Gemini may return content as block lists)."""
    text = getattr(message, "text", None)
    if text:  # property in langchain-core 1.x (callable-str compat wrapper)
        return str(text)
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            b.get("text", "")
            for b in content
            if isinstance(b, dict) and b.get("type") == "text"
        ).strip()
    return str(content)


# ---------------------------------------------------------------------------
# The turn
# ---------------------------------------------------------------------------


def _capabilities(*, voice: bool = False, vision: bool = False) -> ModelCapabilities:
    if voice:
        from app.core import llm

        provider, model = llm.model_identity(voice=True)
        return resolve_capabilities(
            provider,
            model,
            vision_override=settings.llm_supports_vision,
            # Membership in a provider profile's voice_models is the declaration
            # that this model accepts native audio input.
            audio_override=True,
        )

    from app.core import llm

    if vision:
        try:
            provider, model = llm.vision_model_identity()
        except ValueError:
            logger.warning(
                "Image received but no vision-capable model is configured; "
                "the agent will use a text fallback"
            )
            return ModelCapabilities()
        return resolve_capabilities(
            provider,
            model,
            # Membership in the vision pool is an explicit declaration for
            # providers/models the built-in registry does not recognize.
            vision_override=(
                settings.llm_supports_vision
                if settings.llm_supports_vision is not None
                else True
            ),
            audio_override=settings.llm_supports_audio,
        )

    provider, model = llm.model_identity()
    return resolve_capabilities(
        provider,
        model,
        vision_override=settings.llm_supports_vision,
        audio_override=settings.llm_supports_audio,
    )


async def _transcribe_if_needed(
    inbound: InboundMessage, caps: ModelCapabilities, *, force: bool = False
) -> InboundMessage:
    """STT pre-pass (ADR-010): set `inbound.text` from the audio transcript.

    Runs for an audio message when the selected model lacks native audio, or
    when a failed native-audio pool needs a text fallback. Otherwise (and on
    any STT failure) returns the inbound unchanged, so `_current_message`
    keeps its graceful text fallback. Never raises — STT must not break a turn.
    """
    if (
        inbound.type != "audio"
        or inbound.text
        or (caps.audio and not force)
        or not transcription.stt_enabled()
    ):
        return inbound
    transcript = await transcription.transcribe_data_uri(inbound.media_url)
    if not transcript:
        return inbound
    logger.info("STT transcribed inbound audio (%d chars)", len(transcript))
    return inbound.model_copy(update={"text": transcript})


async def _invoke(
    context: TurnContext,
    messages: list,
    model: BaseChatModel | None,
    *,
    raise_on_error: bool = False,
) -> list[OutboundMessage]:
    """Run the assembled message list through the agent → canonical reply."""
    agent = _build_agent(model) if model is not None else _get_agent()
    try:
        result = await agent.ainvoke({"messages": messages}, context=context)
        reply = _extract_text(result["messages"][-1]).strip()
    except Exception:
        logger.exception("Agent turn failed for conversation %s", context.conversation_id)
        if raise_on_error:
            raise
        reply = settings.fallback_reply

    return [OutboundMessage(type="text", text=reply or settings.fallback_reply)]


async def run_turn(
    session: AsyncSession,
    conversation: Conversation,
    inbound: InboundMessage,
    *,
    model: BaseChatModel | None = None,
) -> list[OutboundMessage]:
    """Produce the agent's reply (1..N messages) for one inbound message.

    `model` overrides the configured LLM (tests inject a scripted fake).
    """
    agent, persona = await agent_service.resolve_turn_setup(session, conversation)
    from app.core import llm

    voice_route = model is None and inbound.type == "audio" and bool(llm.voice_models())
    vision_route = model is None and inbound.type == "image"
    caps = _capabilities(voice=voice_route, vision=vision_route)
    if model is None and inbound.type == "audio" and not voice_route and llm.has_provider_config():
        # General pools may mix audio-capable and text-only models. Keep audio
        # out of that route; use STT (or the existing type-it fallback).
        caps = ModelCapabilities(vision=caps.vision, audio=False)
    inbound = await _transcribe_if_needed(inbound, caps)
    context = TurnContext(
        session=session,
        contact_id=conversation.contact_id,
        conversation_id=conversation.id,
        config=agent,
    )
    fragments = await registry.get_prompt_fragments(context, inbound.text or "")
    current = _current_message(inbound, caps, voice_route=voice_route)
    messages = [
        _system_message(agent, persona, fragments, caps),
        *await _history_messages(session, conversation.id, settings.history_limit),
        current,
    ]
    if voice_route:
        model = llm.get_voice_chat_model()
        try:
            return await _invoke(context, messages, model, raise_on_error=True)
        except Exception:
            logger.warning(
                "Voice model pool failed for conversation %s; retrying with transcription and the general model",
                context.conversation_id,
            )
            fallback_inbound = await _transcribe_if_needed(
                inbound, ModelCapabilities(audio=False), force=True
            )
            fallback_caps = _capabilities()
            # Do not send the audio block to a model from the general pool.
            fallback_caps = ModelCapabilities(vision=fallback_caps.vision, audio=False)
            fragments = await registry.get_prompt_fragments(
                context, fallback_inbound.text or ""
            )
            fallback_messages = [
                _system_message(agent, persona, fragments, fallback_caps),
                *await _history_messages(
                    session, conversation.id, settings.history_limit
                ),
                _current_message(fallback_inbound, fallback_caps),
            ]
            return await _invoke(context, fallback_messages, llm.get_chat_model())

    if model is None and inbound.type == "image" and _has_media_blocks(current):
        model = llm.get_vision_chat_model()
    elif model is None and _has_media_blocks(current):
        model = llm.get_media_chat_model()
    return await _invoke(context, messages, model)


async def _message_to_inbound(message: Message) -> InboundMessage:
    """Re-hydrate a persisted inbound row into a turn-ready InboundMessage.

    Media bytes live in the bucket (ADR-003); the row holds only the object
    key. Re-fetch and rebuild the `data:` URI so the coalesced turn is as
    multimodal as the synchronous one. No bucket (or fetch failure) → media
    drops to None, which `_current_message` renders as a text fallback.
    """
    media_url = None
    if storage.is_media_key(message.media_url) and storage.is_configured():
        try:
            media_url = await storage.get_media_data_uri(message.media_url)
        except Exception:
            logger.warning(
                "Could not re-hydrate media %s for coalesced turn — text fallback",
                message.media_url,
            )
    return InboundMessage(
        type=message.type,
        text=message.text,
        media_url=media_url,
        raw=message.meta or {},
    )


async def run_coalesced_turn(
    session: AsyncSession,
    conversation: Conversation,
    batch: list[Message],
    *,
    model: BaseChatModel | None = None,
) -> list[OutboundMessage]:
    """One turn over a burst of inbound messages (ADR-008).

    `batch` is the ordered list of pending inbound rows. They are fed as the
    turn's current input (one Human message each, in order) and excluded from
    history. Prompt fragments (e.g. memory retrieval) are keyed on their
    concatenated text.
    """
    agent, persona = await agent_service.resolve_turn_setup(session, conversation)
    query = "\n".join(m.text for m in batch if m.text)
    context = TurnContext(
        session=session,
        contact_id=conversation.contact_id,
        conversation_id=conversation.id,
        config=agent,
    )
    fragments = await registry.get_prompt_fragments(context, query)
    from app.core import llm

    inbounds = [await _message_to_inbound(m) for m in batch]
    has_audio = any(inbound.type == "audio" for inbound in inbounds)
    has_image = any(inbound.type == "image" for inbound in inbounds)
    voice_route = (
        model is None and has_audio and not has_image and bool(llm.voice_models())
    )
    vision_route = model is None and has_image
    caps = _capabilities(voice=voice_route, vision=vision_route)
    if model is None and has_audio and not voice_route and llm.has_provider_config():
        caps = ModelCapabilities(vision=caps.vision, audio=False)
    prepared = [
        await _transcribe_if_needed(inbound, caps) for inbound in inbounds
    ]
    current = [_current_message(inbound, caps, voice_route=voice_route) for inbound in prepared]
    messages = [
        _system_message(agent, persona, fragments, caps),
        *await _history_messages(
            session, conversation.id, settings.history_limit, exclude_pending=True
        ),
        *current,
    ]
    if voice_route:
        model = llm.get_voice_chat_model()
        try:
            return await _invoke(context, messages, model, raise_on_error=True)
        except Exception:
            logger.warning(
                "Voice model pool failed for coalesced conversation %s; retrying with transcription and the general model",
                context.conversation_id,
            )
            fallback_caps = _capabilities()
            fallback_caps = ModelCapabilities(vision=fallback_caps.vision, audio=False)
            fallback_inbounds = [
                await _transcribe_if_needed(
                    inbound, ModelCapabilities(audio=False), force=True
                )
                for inbound in inbounds
            ]
            fallback_query = "\n".join(
                inbound.text for inbound in fallback_inbounds if inbound.text
            )
            fallback_fragments = await registry.get_prompt_fragments(
                context, fallback_query
            )
            fallback_messages = [
                _system_message(agent, persona, fallback_fragments, fallback_caps),
                *await _history_messages(
                    session,
                    conversation.id,
                    settings.history_limit,
                    exclude_pending=True,
                ),
                *[
                    _current_message(inbound, fallback_caps)
                    for inbound in fallback_inbounds
                ],
            ]
            return await _invoke(context, fallback_messages, llm.get_chat_model())

    if model is None and has_image and any(_has_media_blocks(c) for c in current):
        model = llm.get_vision_chat_model()
    elif model is None and any(_has_media_blocks(c) for c in current):
        model = llm.get_media_chat_model()
    return await _invoke(context, messages, model)
