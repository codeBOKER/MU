"""JWT-protected management endpoints for managed WhatsApp accounts."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.session import get_session
from app.models import WahaChannel
from app.schemas.admin_waha import (
    WahaChannelCreate,
    WahaChannelResponse,
    WahaChatSyncResponse,
    WahaQrResponse,
)
from app.services import waha_channels, waha_gateway
from app.services.waha_api import WahaApiError
from app.services.waha_manager import WahaRuntimeError

router = APIRouter()


def _raise_http(exc: WahaApiError | WahaRuntimeError) -> None:
    code = exc.status_code if 400 <= exc.status_code < 600 else 502
    raise HTTPException(status_code=code, detail={"code": exc.code, "message": exc.message}) from exc


async def _get_channel(session: AsyncSession, channel_id: uuid.UUID) -> WahaChannel:
    channel = await waha_channels.get_channel(session, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail={"code": "CHANNEL_NOT_FOUND", "message": "WhatsApp channel was not found."})
    return channel


@router.post("/channels", response_model=WahaChannelResponse, status_code=201)
async def create_channel(
    payload: WahaChannelCreate,
    session: AsyncSession = Depends(get_session),
) -> WahaChannelResponse:
    try:
        channel, _ = await waha_channels.create_channel(
            session,
            display_name=payload.display_name,
            request_id=payload.request_id,
        )
    except (WahaApiError, WahaRuntimeError) as exc:
        await session.commit()
        _raise_http(exc)
    return WahaChannelResponse(**waha_channels.serialize(channel))


@router.get("/channels", response_model=list[WahaChannelResponse])
async def list_channels(
    session: AsyncSession = Depends(get_session),
) -> list[WahaChannelResponse]:
    channels = await waha_channels.list_channels(session)
    for channel in channels:
        if channel.status in {"STARTING", "SCAN_QR_CODE", "UNREACHABLE"}:
            try:
                await waha_channels.refresh_status(session, channel)
            except (WahaApiError, WahaRuntimeError) as exc:
                channel.status = "UNREACHABLE"
                channel.last_error = exc.message[:500]
    return [WahaChannelResponse(**waha_channels.serialize(channel)) for channel in channels]


@router.get("/channels/{channel_id}", response_model=WahaChannelResponse)
async def get_channel(
    channel_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> WahaChannelResponse:
    channel = await _get_channel(session, channel_id)
    return WahaChannelResponse(**waha_channels.serialize(channel))


@router.get("/channels/{channel_id}/status", response_model=WahaChannelResponse)
async def get_channel_status(
    channel_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> WahaChannelResponse:
    channel = await _get_channel(session, channel_id)
    try:
        await waha_channels.refresh_status(session, channel)
    except (WahaApiError, WahaRuntimeError) as exc:
        _raise_http(exc)
    return WahaChannelResponse(**waha_channels.serialize(channel))


@router.get("/channels/{channel_id}/qr", response_model=WahaQrResponse)
async def get_channel_qr(
    channel_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> WahaQrResponse:
    channel = await _get_channel(session, channel_id)
    try:
        return WahaQrResponse(**await waha_channels.get_qr(session, channel))
    except (WahaApiError, WahaRuntimeError) as exc:
        _raise_http(exc)


@router.post("/channels/{channel_id}/restart", response_model=WahaChannelResponse)
async def restart_channel(
    channel_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> WahaChannelResponse:
    channel = await _get_channel(session, channel_id)
    try:
        await waha_channels.operate_session(session, channel, "restart")
    except (WahaApiError, WahaRuntimeError) as exc:
        _raise_http(exc)
    return WahaChannelResponse(**waha_channels.serialize(channel))


@router.post("/channels/{channel_id}/disconnect", response_model=WahaChannelResponse)
async def disconnect_channel(
    channel_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> WahaChannelResponse:
    channel = await _get_channel(session, channel_id)
    try:
        await waha_channels.operate_session(session, channel, "disconnect")
    except (WahaApiError, WahaRuntimeError) as exc:
        _raise_http(exc)
    return WahaChannelResponse(**waha_channels.serialize(channel))


@router.post("/channels/{channel_id}/stop", response_model=WahaChannelResponse)
async def stop_channel(
    channel_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> WahaChannelResponse:
    channel = await _get_channel(session, channel_id)
    try:
        await waha_channels.operate_session(session, channel, "stop")
    except (WahaApiError, WahaRuntimeError) as exc:
        _raise_http(exc)
    return WahaChannelResponse(**waha_channels.serialize(channel))


@router.post(
    "/channels/{channel_id}/chats/sync", response_model=WahaChatSyncResponse
)
async def sync_channel_chats(
    channel_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=50),
    session: AsyncSession = Depends(get_session),
) -> WahaChatSyncResponse:
    channel = await _get_channel(session, channel_id)
    try:
        return await waha_gateway.sync_recent_chats(
            session,
            limit=limit,
            session_id=channel.session_id,
            channel_instance_id=channel.id,
        )
    except waha_gateway.WahaGatewayError as exc:
        _raise_http(exc)


@router.delete("/channels/{channel_id}", status_code=204)
async def delete_channel(
    channel_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    channel = await _get_channel(session, channel_id)
    try:
        await waha_channels.delete_channel(session, channel)
    except (WahaApiError, WahaRuntimeError) as exc:
        _raise_http(exc)
