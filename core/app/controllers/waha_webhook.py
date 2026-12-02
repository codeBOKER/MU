"""Secure WAHA callbacks and the internal adapter configuration seam."""

import hashlib
import hmac
import json
import logging

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.db.session import get_session
from app.models import WahaChannel
from app.services.waha_manager import (
    WahaRuntimeError,
    get_connection,
    get_runtime_secrets,
)

logger = logging.getLogger(__name__)
router = APIRouter()
internal_router = APIRouter()


async def verify_internal_key(
    x_internal_api_key: str | None = Header(default=None),
) -> None:
    if not settings.internal_api_key:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "INTERNAL_API_KEY_REQUIRED",
                "message": "Set INTERNAL_API_KEY before enabling the managed WhatsApp adapter.",
            },
        )
    if x_internal_api_key != settings.internal_api_key:
        raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "Invalid internal API key"})


def _gateway_url() -> str | None:
    if settings.channel_whatsapp_waha_url:
        return settings.channel_whatsapp_waha_url.strip().rstrip("/")
    value = settings.channel_whatsapp_waha_send_url
    if value:
        value = value.strip().rstrip("/")
        return value[:-5] if value.endswith("/send") else value
    return None


@router.post("/waha")
async def waha_webhook(
    request: Request,
    x_webhook_hmac: str | None = Header(default=None),
    x_webhook_hmac_algorithm: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
):
    raw = await request.body()
    runtime = await get_runtime_secrets(session)
    if runtime is None or not x_webhook_hmac:
        raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "Missing WAHA webhook signature"})
    algorithm = (x_webhook_hmac_algorithm or "sha512").strip().lower().replace("-", "")
    if algorithm != "sha512":
        raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "Unsupported WAHA webhook signature"})
    provided = x_webhook_hmac.strip().lower().removeprefix("sha512=")
    expected = hmac.new(runtime.webhook_secret.encode(), raw, hashlib.sha512).hexdigest()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "Invalid WAHA webhook signature"})
    try:
        event = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail={"code": "INVALID_JSON", "message": "Webhook body is not JSON"}) from exc
    if not isinstance(event, dict):
        raise HTTPException(status_code=400, detail={"code": "INVALID_EVENT", "message": "Webhook body must be an object"})
    session_id = event.get("session")
    if not isinstance(session_id, str):
        raise HTTPException(status_code=400, detail={"code": "INVALID_EVENT", "message": "Webhook has no session identifier"})

    result = await session.exec(
        select(WahaChannel).where(
            WahaChannel.session_id == session_id,
            WahaChannel.is_deleted.is_(False),
        )
    )
    channel = result.first()
    if channel is None:
        # A deleted channel may still have a delivery in WAHA's retry queue.
        return {"status": "ignored"}

    event_type = event.get("event")
    if event_type == "session.status":
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        status = str(payload.get("status") or "UNKNOWN").upper()
        old = channel.status
        channel.status = status
        if isinstance(payload.get("me"), dict):
            channel.me = payload["me"]
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        if status == "WORKING" and old != "WORKING":
            from app.services.waha_channels import _now

            channel.last_connected_at = _now()
        if status == "FAILED":
            channel.last_error = str(data.get("reason") or "WAHA session failed")[:500]
        else:
            channel.last_error = None
        return {"status": "updated"}

    if event_type in {"message", "message.any"}:
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        if (
            payload.get("fromMe") is True
            and str(payload.get("source") or "").lower() == "app"
        ):
            from app.services.waha_gateway import capture_app_outgoing_message

            return {
                "status": await capture_app_outgoing_message(session, channel, event)
            }

    if event_type not in {"message", "message.any", "message.ack"}:
        return {"status": "ignored"}
    gateway = _gateway_url()
    if not gateway:
        raise HTTPException(status_code=503, detail={"code": "GATEWAY_NOT_CONFIGURED", "message": "The WhatsApp message adapter is unavailable."})
    headers = {"X-Internal-API-Key": settings.internal_api_key} if settings.internal_api_key else {}
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(f"{gateway}/internal/webhook", content=raw, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning(
            "WAHA adapter unreachable for session %s at %s (%s: %r)",
            session_id,
            gateway,
            type(exc).__name__,
            exc,
        )
        raise HTTPException(status_code=502, detail={"code": "GATEWAY_UNREACHABLE", "message": "Could not reach the WhatsApp message adapter."}) from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail={"code": "GATEWAY_PROCESSING_FAILED", "message": "The WhatsApp message adapter could not process this event."})
    return {"status": "forwarded"}


@internal_router.get("/runtime", dependencies=[Depends(verify_internal_key)])
async def waha_runtime_config(session: AsyncSession = Depends(get_session)) -> dict:
    try:
        connection = await get_connection(session)
    except WahaRuntimeError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    return {
        "base_url": connection.base_url,
        "api_key": connection.api_key,
    }

