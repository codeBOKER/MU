"""Core -> whatsapp-waha gateway client and idempotent recent chat sync."""

import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.models import Message, WahaChannel
from app.schemas.admin_waha import (
    WahaChatSyncResponse,
    WahaSyncedChatItem,
    WahaSyncedMessagePreview,
)
from app.schemas.ingest import ContactPayload
from app.services.ingest_service import (
    _to_naive_utc,
    acquire_turn_lock,
    get_or_create_conversation,
    upsert_contact,
)

logger = logging.getLogger(__name__)

GATEWAY_TIMEOUT_SECONDS = 30.0
CHANNEL = "whatsapp-waha"


class WahaGatewayError(Exception):
    """Error talking to the whatsapp-waha gateway or underlying WAHA server."""

    def __init__(self, code: str, status_code: int, message: str):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.message = message


def waha_gateway_base_url() -> str | None:
    """Resolve whatsapp-waha base URL from explicit setting or /send URL."""
    if settings.channel_whatsapp_waha_url:
        return settings.channel_whatsapp_waha_url.strip().rstrip("/")
    send_url = settings.channel_whatsapp_waha_send_url
    if not send_url:
        return None
    base = send_url.strip().rstrip("/")
    if base.endswith("/send"):
        base = base[: -len("/send")]
    return base or None


def _internal_headers() -> dict[str, str]:
    if settings.internal_api_key:
        return {"X-Internal-API-Key": settings.internal_api_key}
    return {}


async def _gateway_request(
    method: str, path: str, *, params: dict | None = None
) -> dict:
    base_url = waha_gateway_base_url()
    if not base_url:
        raise WahaGatewayError(
            "CHANNEL_NOT_CONFIGURED",
            503,
            "WhatsApp WAHA gateway URL is not configured (set CHANNEL_WHATSAPP_WAHA_SEND_URL or CHANNEL_WHATSAPP_WAHA_URL)",
        )
    url = f"{base_url}{path}"
    try:
        async with httpx.AsyncClient(timeout=GATEWAY_TIMEOUT_SECONDS) as client:
            response = await client.request(
                method, url, params=params, headers=_internal_headers()
            )
    except httpx.HTTPError as exc:
        logger.warning("whatsapp-waha gateway unreachable (%s %s): %s", method, path, exc)
        raise WahaGatewayError(
            "GATEWAY_UNREACHABLE",
            502,
            "Could not reach the whatsapp-waha gateway",
        ) from exc

    if response.status_code >= 400:
        code = "WAHA_ERROR"
        message = f"WAHA gateway failed (HTTP {response.status_code})"
        try:
            detail = response.json().get("detail")
            if isinstance(detail, dict):
                code = str(detail.get("code") or code)
                message = str(detail.get("message") or message)
            elif isinstance(detail, str) and detail:
                message = detail
        except Exception:
            pass
        raise WahaGatewayError(code, response.status_code, message)

    try:
        data = response.json()
    except Exception as exc:
        raise WahaGatewayError("INVALID_RESPONSE", 502, "Invalid JSON from gateway") from exc
    return data if isinstance(data, dict) else {}


async def get_status() -> dict:
    return await _gateway_request("GET", "/waha/status")


async def start_session() -> dict:
    return await _gateway_request("POST", "/waha/session/start")


async def restart_session() -> dict:
    return await _gateway_request("POST", "/waha/session/restart")


async def logout_session() -> dict:
    return await _gateway_request("POST", "/waha/session/logout")


async def get_qr() -> dict:
    return await _gateway_request("GET", "/waha/qr")


async def fetch_chats(
    *, limit: int = 20, messages_limit: int = 20, session_id: str | None = None
) -> list[dict]:
    params = {"limit": limit, "messages_limit": messages_limit}
    if session_id:
        params["session"] = session_id
    data = await _gateway_request(
        "GET",
        "/waha/chats",
        params=params,
    )
    chats = data.get("chats")
    return chats if isinstance(chats, list) else []


def _outgoing_chat_id(payload: dict) -> str | None:
    """Resolve the other side of a WAHA message sent from a linked device."""
    raw = payload.get("id")
    data = payload.get("_data") if isinstance(payload.get("_data"), dict) else {}
    key = data.get("key") if isinstance(data.get("key"), dict) else {}
    info = data.get("Info") if isinstance(data.get("Info"), dict) else {}

    candidates = [
        payload.get("chatId"),
        key.get("remoteJid"),
        info.get("Chat"),
    ]
    if isinstance(raw, str):
        parts = raw.split("_", 2)
        if len(parts) == 3 and parts[0].lower() in {"true", "false"}:
            candidates.append(parts[1])
    candidates.extend((payload.get("to"), payload.get("from")))

    for candidate in candidates:
        if not isinstance(candidate, str) or not candidate.strip():
            continue
        chat_id = candidate.strip()
        if chat_id.lower() == "me":
            continue
        if chat_id.lower().endswith("@s.whatsapp.net"):
            chat_id = f"{chat_id.rpartition('@')[0]}@c.us"
        if chat_id.lower().endswith(("@g.us", "@broadcast", "@newsletter")):
            return None
        return chat_id
    return None


def _outgoing_type(payload: dict) -> str:
    media = payload.get("media") if isinstance(payload.get("media"), dict) else {}
    mime = str(media.get("mimetype") or "").lower()
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("audio/"):
        return "audio"
    if mime.startswith("video/"):
        return "video"
    if media or payload.get("hasMedia"):
        return "document"
    if isinstance(payload.get("body"), str) and payload["body"]:
        return "text"
    raw_type = str(payload.get("type") or "unsupported").lower()
    return {"chat": "text", "ptt": "audio"}.get(raw_type, raw_type[:20])


def _outgoing_display_name(payload: dict) -> str | None:
    data = payload.get("_data") if isinstance(payload.get("_data"), dict) else {}
    for candidate in (
        data.get("pushName"),
        payload.get("pushName"),
        payload.get("notifyName"),
    ):
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return None


async def capture_app_outgoing_message(
    session: AsyncSession, channel: WahaChannel, event: dict
) -> str:
    """Persist direct messages sent from a linked phone without starting a turn.

    WAHA's `message.any` includes messages sent by the account itself. Only
    `source=app` events are captured here; messages sent through WAHA's API
    are already persisted by the Chasqui send path.
    """
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    if (
        payload.get("fromMe") is not True
        or str(payload.get("source") or "").lower() != "app"
    ):
        return "ignored"
    chat_id = _outgoing_chat_id(payload)
    if not chat_id:
        return "ignored"

    wamid = payload.get("id")
    if not isinstance(wamid, str) or not wamid:
        wamid = event.get("id")
    if not isinstance(wamid, str) or not wamid:
        wamid = None

    await acquire_turn_lock(session, CHANNEL, chat_id, channel.id)
    contact = await upsert_contact(
        session,
        CHANNEL,
        ContactPayload(
            external_id=chat_id,
            wa_id=(
                chat_id.partition("@")[0]
                if chat_id.lower().endswith(("@c.us", "@s.whatsapp.net"))
                else None
            ),
            display_name=_outgoing_display_name(payload),
            metadata={"waha_chat_id": chat_id, "waha_session": channel.session_id},
            channel_instance_id=channel.id,
        ),
    )
    conversation = await get_or_create_conversation(session, contact.id)

    if wamid:
        existing = (
            await session.exec(
                select(Message).where(
                    Message.conversation_id == conversation.id,
                    col(Message.meta)["wamid"].astext == wamid,
                )
            )
        ).first()
        if existing is not None:
            return "duplicate"

    body = payload.get("body")
    text = body if isinstance(body, str) and body else None
    media = payload.get("media") if isinstance(payload.get("media"), dict) else {}
    media_meta = None
    if media or payload.get("hasMedia"):
        media_meta = {
            "mimetype": media.get("mimetype"),
            "filename": media.get("filename"),
            "url_present": bool(media.get("url")),
        }
    meta = {
        "wamid": wamid,
        "waha_chat_id": chat_id,
        "waha_session": channel.session_id,
        "source": "app",
        "from_me": True,
    }
    if media_meta:
        meta["media"] = media_meta

    now = _to_naive_utc(None)
    created_at = _parse_dt(payload.get("timestamp"))
    session.add(
        Message(
            conversation_id=conversation.id,
            direction="out",
            type=_outgoing_type(payload),
            text=text,
            meta=meta,
            created_at=created_at,
            processed_at=now,
        )
    )
    conversation.updated_at = max(conversation.updated_at, created_at)
    contact.updated_at = max(contact.updated_at, created_at)
    session.add(conversation)
    session.add(contact)
    await session.flush()
    return "stored"


def _parse_dt(value) -> datetime:
    if isinstance(value, datetime):
        return _to_naive_utc(value)
    if isinstance(value, (int, float)):
        timestamp = float(value)
        if timestamp > 1e12:
            timestamp /= 1000.0
        if timestamp > 0:
            try:
                return datetime.fromtimestamp(timestamp, tz=timezone.utc).replace(
                    tzinfo=None
                )
            except (OverflowError, OSError, ValueError):
                pass
    if isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return _to_naive_utc(dt)
        except ValueError:
            pass
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def sync_recent_chats(
    session: AsyncSession,
    *,
    limit: int = 20,
    messages_limit: int = 20,
    session_id: str | None = None,
    channel_instance_id=None,
) -> WahaChatSyncResponse:
    """Fetch recent direct chats from WAHA and persist them without triggering agent turns."""
    raw_chats = await fetch_chats(
        limit=limit, messages_limit=messages_limit, session_id=session_id
    )
    synced_messages_total = 0
    synced_items: list[WahaSyncedChatItem] = []

    for chat in raw_chats:
        if not isinstance(chat, dict):
            continue
        external_id = str(chat.get("external_id") or "").strip()
        if not external_id:
            continue

        await acquire_turn_lock(
            session, CHANNEL, external_id, channel_instance_id
        )
        contact = await upsert_contact(
            session,
            CHANNEL,
            ContactPayload(
                external_id=external_id,
                wa_id=chat.get("wa_id"),
                display_name=chat.get("display_name"),
                metadata=chat.get("metadata") if isinstance(chat.get("metadata"), dict) else {},
                channel_instance_id=channel_instance_id,
            ),
        )
        conversation = await get_or_create_conversation(session, contact.id)

        existing_meta_rows = (
            await session.exec(
                select(Message.meta).where(Message.conversation_id == conversation.id)
            )
        ).all()
        existing_wamids = {
            meta.get("wamid")
            for meta in existing_meta_rows
            if isinstance(meta, dict) and meta.get("wamid")
        }

        now_naive = _to_naive_utc(None)
        latest_ts: datetime | None = None
        new_count = 0
        raw_messages = chat.get("messages")
        if isinstance(raw_messages, list):
            for msg in raw_messages:
                if not isinstance(msg, dict):
                    continue
                wamid = msg.get("wamid")
                created_at = _parse_dt(msg.get("created_at"))
                if latest_ts is None or created_at > latest_ts:
                    latest_ts = created_at
                if wamid and wamid in existing_wamids:
                    continue
                if wamid:
                    existing_wamids.add(wamid)

                direction = "out" if msg.get("direction") == "out" else "in"
                msg_type = str(msg.get("type") or "text")[:20]
                raw_meta = msg.get("raw") if isinstance(msg.get("raw"), dict) else {}
                meta = {**raw_meta}
                if wamid:
                    meta["wamid"] = wamid

                session.add(
                    Message(
                        conversation_id=conversation.id,
                        direction=direction,
                        type=msg_type,
                        text=msg.get("text"),
                        media_url=None,
                        meta=meta,
                        created_at=created_at,
                        # Mark historical messages processed so the coalesce worker never
                        # fires automated replies on imported chat history.
                        processed_at=now_naive,
                    )
                )
                new_count += 1
                synced_messages_total += 1

        if latest_ts is not None:
            if latest_ts > conversation.updated_at:
                conversation.updated_at = latest_ts
                session.add(conversation)
            if latest_ts > contact.updated_at:
                contact.updated_at = latest_ts
                session.add(contact)

        await session.flush()

        total_msgs = (
            await session.exec(
                select(func.count())
                .select_from(Message)
                .where(Message.conversation_id == conversation.id)
            )
        ).one()
        newest_msg = (
            await session.exec(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(col(Message.created_at).desc())
                .limit(1)
            )
        ).first()

        synced_items.append(
            WahaSyncedChatItem(
                contact_id=contact.id,
                external_id=contact.external_id,
                wa_id=contact.wa_id,
                display_name=contact.display_name,
                message_count=total_msgs,
                new_messages=new_count,
                last_message=(
                    WahaSyncedMessagePreview(
                        direction=newest_msg.direction,
                        type=newest_msg.type,
                        text=newest_msg.text,
                        created_at=newest_msg.created_at,
                    )
                    if newest_msg
                    else None
                ),
            )
        )

    await session.commit()
    return WahaChatSyncResponse(
        fetched_chats=len(synced_items),
        synced_messages=synced_messages_total,
        chats=synced_items,
    )
