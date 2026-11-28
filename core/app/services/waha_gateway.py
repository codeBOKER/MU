"""Core -> whatsapp-waha gateway client and idempotent recent chat sync."""

import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.models import Message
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


async def fetch_chats(*, limit: int = 20, messages_limit: int = 20) -> list[dict]:
    data = await _gateway_request(
        "GET",
        "/waha/chats",
        params={"limit": limit, "messages_limit": messages_limit},
    )
    chats = data.get("chats")
    return chats if isinstance(chats, list) else []


def _parse_dt(value) -> datetime:
    if isinstance(value, datetime):
        return _to_naive_utc(value)
    if isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return _to_naive_utc(dt)
        except ValueError:
            pass
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def sync_recent_chats(
    session: AsyncSession, *, limit: int = 20, messages_limit: int = 20
) -> WahaChatSyncResponse:
    """Fetch recent direct chats from WAHA and persist them without triggering agent turns."""
    raw_chats = await fetch_chats(limit=limit, messages_limit=messages_limit)
    synced_messages_total = 0
    synced_items: list[WahaSyncedChatItem] = []

    for chat in raw_chats:
        if not isinstance(chat, dict):
            continue
        external_id = str(chat.get("external_id") or "").strip()
        if not external_id:
            continue

        await acquire_turn_lock(session, CHANNEL, external_id)
        contact = await upsert_contact(
            session,
            CHANNEL,
            ContactPayload(
                external_id=external_id,
                wa_id=chat.get("wa_id"),
                display_name=chat.get("display_name"),
                metadata=chat.get("metadata") if isinstance(chat.get("metadata"), dict) else {},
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
