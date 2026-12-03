"""Fetch and normalize recent WhatsApp direct chats from WAHA."""

import asyncio
import logging
from datetime import datetime, timezone

from app.handlers.inbound import (
    _as_dict,
    _display_name,
    _is_direct_chat,
    _media_type,
    _pn_from_payload,
    _wa_id,
)
from app.services.waha_client import WahaClient

logger = logging.getLogger(__name__)

_WAHA_TYPE_MAP = {
    "chat": "text",
    "text": "text",
    "image": "image",
    "video": "video",
    "audio": "audio",
    "ptt": "audio",
    "document": "document",
}


def _extract_id(value) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict):
        serialized = value.get("_serialized")
        if isinstance(serialized, str) and serialized.strip():
            return serialized.strip()
        user = value.get("user")
        server = value.get("server")
        if isinstance(user, str) and isinstance(server, str) and user and server:
            return f"{user}@{server}"
    return None


def _parse_timestamp(value) -> datetime | None:
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e12:
            ts /= 1000.0
        if ts > 0:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _chat_timestamp(chat: dict) -> float:
    last_msg = _as_dict(chat.get("lastMessage"))
    for candidate in (
        last_msg.get("timestamp"),
        chat.get("conversationTimestamp"),
        chat.get("timestamp"),
    ):
        dt = _parse_timestamp(candidate)
        if dt is not None:
            return dt.timestamp()
    return 0.0


def normalize_history_message(raw_msg: dict, chat_id: str) -> dict | None:
    """Normalize a single WAHA chat message into a core-syncable message dict."""
    if not isinstance(raw_msg, dict):
        return None
    body = raw_msg.get("body")
    text = body if isinstance(body, str) and body else None
    media = _as_dict(raw_msg.get("media"))
    has_media = bool(raw_msg.get("hasMedia") or media)

    if has_media:
        if media.get("mimetype"):
            mtype = _media_type(media)
        else:
            mtype = _WAHA_TYPE_MAP.get(str(raw_msg.get("type") or "").lower(), "document")
    elif text is not None:
        mtype = "text"
    else:
        raw_type = str(raw_msg.get("type") or "").lower()
        if raw_type in ("e2e_notification", "notification_template", "ciphertext", "protocol"):
            return None
        mtype = _WAHA_TYPE_MAP.get(raw_type, "unsupported")
        if mtype == "unsupported" and text is None:
            return None

    dt = _parse_timestamp(raw_msg.get("timestamp")) or datetime.now(timezone.utc)
    msg_id = _extract_id(raw_msg.get("id"))

    return {
        "wamid": msg_id,
        "direction": "out" if raw_msg.get("fromMe") is True else "in",
        "type": mtype,
        "text": text,
        "created_at": dt.isoformat(),
        "raw": {
            "wamid": msg_id,
            "waha_chat_id": chat_id,
            "source": raw_msg.get("source"),
            "synced_from_waha": True,
        },
    }


def _extract_chat_display_name(chat: dict, last_msg: dict) -> str | None:
    for candidate in (
        chat.get("name"),
        chat.get("pushName"),
        chat.get("pushname"),
    ):
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    if last_msg and not last_msg.get("fromMe"):
        return _display_name(last_msg)
    return None


async def _hydrate_chat(
    waha: WahaClient,
    chat: dict,
    *,
    messages_limit: int,
    semaphore: asyncio.Semaphore,
) -> dict | None:
    chat_id = _extract_id(chat.get("id"))
    if not chat_id or not _is_direct_chat(chat_id) or chat_id.lower() == "status@broadcast":
        return None

    last_msg = _as_dict(chat.get("lastMessage"))
    wa_id = _wa_id(chat_id) or (_pn_from_payload(last_msg) if last_msg else None)
    display_name = _extract_chat_display_name(chat, last_msg)
    metadata: dict = {"waha_chat_id": chat_id, "waha_session": waha.session}
    picture = chat.get("picture")
    picture_url = picture.get("url") if isinstance(picture, dict) else picture
    if isinstance(picture_url, str) and picture_url.startswith("https://"):
        metadata["profile_picture_url"] = picture_url

    async with semaphore:
        raw_messages = await waha.get_chat_messages(chat_id, limit=messages_limit)
        if not metadata.get("profile_picture_url") and hasattr(
            waha, "get_chat_picture"
        ):
            try:
                picture_info = await waha.get_chat_picture(chat_id)
                picture_url = (
                    picture_info.get("url")
                    if isinstance(picture_info, dict)
                    else None
                )
                if (
                    isinstance(picture_url, str)
                    and picture_url.startswith("https://")
                ):
                    metadata["profile_picture_url"] = picture_url
            except Exception as exc:
                logger.warning(
                    "Failed to fetch chat picture for %s during chat sync: %s",
                    chat_id,
                    exc,
                )
        if not metadata.get("profile_picture_url") and hasattr(
            waha, "get_contact_profile_picture"
        ):
            try:
                picture_info = await waha.get_contact_profile_picture(chat_id)
                picture_url = (
                    picture_info.get("profilePictureURL")
                    if isinstance(picture_info, dict)
                    else None
                )
                if (
                    isinstance(picture_url, str)
                    and picture_url.startswith("https://")
                ):
                    metadata["profile_picture_url"] = picture_url
            except Exception as exc:
                logger.warning(
                    "Failed to fetch profile picture for %s during chat sync: %s",
                    chat_id,
                    exc,
                )
        if not wa_id and chat_id.lower().endswith("@lid") and hasattr(waha, "get_lid_pn"):
            try:
                pn = await waha.get_lid_pn(chat_id)
                if pn:
                    metadata["waha_pn"] = pn
                    wa_id = _wa_id(pn)
            except Exception as exc:
                logger.warning("Failed to resolve LID %s during chat sync: %s", chat_id, exc)

        if (not display_name or not wa_id) and hasattr(waha, "get_contact"):
            try:
                contact_info = await waha.get_contact(chat_id)
                if not contact_info and metadata.get("waha_pn"):
                    contact_info = await waha.get_contact(metadata["waha_pn"])
                if isinstance(contact_info, dict):
                    if not wa_id:
                        num = (
                            contact_info.get("number")
                            or contact_info.get("pn")
                            or contact_info.get("id")
                        )
                        if isinstance(num, str):
                            wa_id = _wa_id(num)
                    if not display_name:
                        for candidate in (
                            contact_info.get("pushname"),
                            contact_info.get("pushName"),
                            contact_info.get("name"),
                            contact_info.get("shortName"),
                        ):
                            if isinstance(candidate, str) and candidate.strip():
                                display_name = candidate.strip()
                                break
            except Exception as exc:
                logger.warning("Failed to fetch contact %s during chat sync: %s", chat_id, exc)

    if not raw_messages and last_msg:
        raw_messages = [last_msg]

    messages = [
        m
        for item in raw_messages
        if (m := normalize_history_message(item, chat_id)) is not None
    ]
    messages.sort(key=lambda m: m["created_at"])

    last_message_at = (
        messages[-1]["created_at"]
        if messages
        else (
            dt.isoformat()
            if (dt := _parse_timestamp(_chat_timestamp(chat) or None)) is not None
            else None
        )
    )

    return {
        "external_id": chat_id,
        "wa_id": wa_id,
        "display_name": display_name,
        "metadata": metadata,
        "last_message_at": last_message_at,
        "messages": messages,
    }


async def fetch_recent_chats(
    waha: WahaClient,
    *,
    limit: int = 20,
    messages_limit: int = 20,
) -> list[dict]:
    """Fetch at least `limit` direct chats from WAHA, sorted newest first."""
    fetch_limit = max(limit * 3, 30)
    raw_chats = await waha.get_chats_overview(limit=fetch_limit, offset=0)

    direct_raw: list[dict] = []
    seen_ids: set[str] = set()
    for chat in raw_chats:
        if not isinstance(chat, dict):
            continue
        chat_id = _extract_id(chat.get("id"))
        if (
            not chat_id
            or chat_id in seen_ids
            or not _is_direct_chat(chat_id)
            or chat_id.lower() == "status@broadcast"
        ):
            continue
        seen_ids.add(chat_id)
        direct_raw.append(chat)

    direct_raw.sort(key=_chat_timestamp, reverse=True)
    selected = direct_raw[:limit]

    semaphore = asyncio.Semaphore(5)
    hydrated = await asyncio.gather(
        *[
            _hydrate_chat(
                waha,
                chat,
                messages_limit=messages_limit,
                semaphore=semaphore,
            )
            for chat in selected
        ]
    )
    chats = [chat for chat in hydrated if chat is not None]
    chats.sort(key=lambda c: c.get("last_message_at") or "", reverse=True)
    return chats
