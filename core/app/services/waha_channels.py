"""Database-backed multi-account WAHA session operations."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import text
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.models import WahaChannel
from app.services.waha_api import WahaApi, WahaApiError
from app.services.waha_manager import ensure_runtime


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _api_status(data: dict, fallback: str = "UNKNOWN") -> str:
    return str(data.get("status") or fallback).upper()


def _phone_number(me: dict | None) -> str | None:
    if not isinstance(me, dict):
        return None
    for key in ("id", "wid", "phoneNumber"):
        value = me.get(key)
        if isinstance(value, str) and value:
            number = value.partition("@")[0].removeprefix("+")
            if number.replace(".", "").isdigit():
                return number
    return None


def _webhook_url(connection) -> str:
    """Use the Compose service URL or Core's Docker host bridge automatically."""
    configured = (settings.waha_webhook_url or "").strip()
    if configured:
        return configured
    if connection.base_url.startswith(("http://127.0.0.1:", "http://localhost:")):
        return f"http://host.docker.internal:{settings.port}/webhooks/waha"
    return f"http://core:{settings.port}/webhooks/waha"


def serialize(channel: WahaChannel, *, exists: bool = True) -> dict:
    return {
        "id": channel.id,
        "session_id": channel.session_id,
        "display_name": channel.display_name,
        "status": channel.status,
        "exists": exists,
        "me": channel.me,
        "phone_number": _phone_number(channel.me),
        "last_connected_at": channel.last_connected_at,
        "last_error": channel.last_error,
        "created_at": channel.created_at,
        "updated_at": channel.updated_at,
    }


async def get_channel(session: AsyncSession, channel_id: uuid.UUID) -> WahaChannel | None:
    result = await session.exec(
        select(WahaChannel).where(
            WahaChannel.id == channel_id,
            WahaChannel.is_deleted.is_(False),
        )
    )
    return result.first()


async def list_channels(session: AsyncSession) -> list[WahaChannel]:
    result = await session.exec(
        select(WahaChannel)
        .where(WahaChannel.is_deleted.is_(False))
        .order_by(WahaChannel.created_at)
    )
    return list(result.all())


async def _refresh(api: WahaApi, channel: WahaChannel) -> dict:
    data = await api.get_status(channel.session_id)
    old_status = channel.status
    channel.status = _api_status(data)
    channel.me = data.get("me") if isinstance(data.get("me"), dict) else None
    channel.last_error = None
    if channel.status == "WORKING" and old_status != "WORKING":
        channel.last_connected_at = _now()
    channel.updated_at = _now()
    return data


async def refresh_status(session: AsyncSession, channel: WahaChannel) -> dict:
    connection = await ensure_runtime(session)
    api = WahaApi(connection)
    try:
        try:
            data = await _refresh(api, channel)
        except WahaApiError as exc:
            if exc.code != "WAHA_SESSION_NOT_FOUND":
                raise
            channel.status = "STOPPED"
            channel.me = None
            channel.last_error = None
            channel.updated_at = _now()
            return {"session": channel.session_id, "status": "STOPPED", "exists": False}
        return {**data, "session": channel.session_id, "exists": True}
    finally:
        await api.close()


async def _ensure_session(session: AsyncSession, channel: WahaChannel) -> dict:
    connection = await ensure_runtime(session)
    api = WahaApi(connection)
    webhook_url = _webhook_url(connection)
    try:
        try:
            data = await api.get_status(channel.session_id)
        except WahaApiError as exc:
            if exc.code != "WAHA_SESSION_NOT_FOUND":
                raise
            data = await api.create_session(
                channel.session_id,
                webhook_url,
                connection.webhook_secret,
            )
        else:
            if not api.has_managed_webhook(data, webhook_url):
                current_config = (
                    data.get("config") if isinstance(data.get("config"), dict) else {}
                )
                await api.update_session_config(
                    channel.session_id,
                    webhook_url,
                    connection.webhook_secret,
                    current_config,
                )
                data = await api.get_status(channel.session_id)
            if _api_status(data) in {"STOPPED", "FAILED"}:
                data = await api.start_session(channel.session_id)
        try:
            latest = await api.get_status(channel.session_id)
            if latest:
                data = latest
        except WahaApiError:
            pass
        await _refresh(api, channel)
        return data
    finally:
        await api.close()


async def create_channel(
    session: AsyncSession,
    *,
    display_name: str | None,
    request_id: uuid.UUID,
) -> tuple[WahaChannel, bool]:
    # A retried create request reuses its initial request id and resolves to
    # the same DB row and stable WAHA session.
    await session.exec(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))").bindparams(
            key=f"waha-create:{request_id}"
        )
    )
    result = await session.exec(
        select(WahaChannel).where(WahaChannel.creation_key == str(request_id))
    )
    channel = result.first()
    created = channel is None
    if channel is None:
        channel_id = uuid.uuid4()
        channel = WahaChannel(
            id=channel_id,
            session_id=f"chasqui_{channel_id.hex}",
            creation_key=str(request_id),
            display_name=(display_name or "WhatsApp account").strip()[:255]
            or "WhatsApp account",
        )
        session.add(channel)
        await session.flush()
    elif channel.is_deleted:
        raise WahaApiError("CHANNEL_DELETED", 410, "This WhatsApp channel was deleted.")

    try:
        await _ensure_session(session, channel)
    except Exception as exc:
        channel.status = "FAILED"
        channel.last_error = str(getattr(exc, "message", exc))[:500]
        channel.updated_at = _now()
        await session.commit()
        raise
    return channel, created


async def operate_session(
    session: AsyncSession,
    channel: WahaChannel,
    action: str,
) -> dict:
    connection = await ensure_runtime(session)
    api = WahaApi(connection)
    try:
        if action == "restart":
            try:
                data = await api.restart_session(channel.session_id)
            except WahaApiError as exc:
                if exc.code != "WAHA_SESSION_NOT_FOUND":
                    raise
                return await _ensure_session(session, channel)
        elif action == "disconnect":
            data = await api.disconnect_session(channel.session_id)
        elif action == "stop":
            data = await api.stop_session(channel.session_id)
        elif action == "start":
            data = await api.start_session(channel.session_id)
        else:
            raise ValueError(f"Unsupported WAHA action: {action}")
        try:
            await _refresh(api, channel)
        except WahaApiError:
            channel.status = _api_status(data)
            channel.updated_at = _now()
        return {**data, "session": channel.session_id, "exists": True}
    finally:
        await api.close()


async def get_qr(session: AsyncSession, channel: WahaChannel) -> dict:
    connection = await ensure_runtime(session)
    api = WahaApi(connection)
    try:
        data = await api.get_qr(channel.session_id)
        return {**data, "channel_id": channel.id}
    finally:
        await api.close()


async def delete_channel(session: AsyncSession, channel: WahaChannel) -> None:
    connection = await ensure_runtime(session)
    api = WahaApi(connection)
    try:
        try:
            await api.delete_session(channel.session_id)
        except WahaApiError as exc:
            if exc.code != "WAHA_SESSION_NOT_FOUND":
                raise
        channel.is_deleted = True
        channel.status = "STOPPED"
        channel.me = None
        channel.last_error = None
        channel.updated_at = _now()
        session.add(channel)
    finally:
        await api.close()


async def restore_channels(session: AsyncSession) -> None:
    channels = await list_channels(session)
    if not channels:
        return
    for channel in channels:
        try:
            await _ensure_session(session, channel)
        except Exception as exc:
            channel.status = "FAILED"
            channel.last_error = str(exc)[:500]
            channel.updated_at = _now()
    await session.commit()

