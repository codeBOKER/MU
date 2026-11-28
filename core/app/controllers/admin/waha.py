"""Admin WhatsApp WAHA endpoints — QR login, session lifecycle, and recent chat sync."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.session import get_session
from app.schemas.admin_waha import (
    WahaChatSyncResponse,
    WahaQrResponse,
    WahaStatusResponse,
)
from app.services import waha_gateway
from app.services.waha_gateway import WahaGatewayError

router = APIRouter()


def _to_status_response(data: dict) -> WahaStatusResponse:
    return WahaStatusResponse(
        configured=True,
        reachable=True,
        session=data.get("session"),
        status=str(data.get("status") or "UNKNOWN"),
        exists=bool(data.get("exists", True)),
        me=data.get("me") if isinstance(data.get("me"), dict) else None,
        error=None,
    )


def _raise_http(exc: WahaGatewayError) -> None:
    status_code = exc.status_code if 400 <= exc.status_code < 600 else 502
    raise HTTPException(
        status_code=status_code,
        detail={"code": exc.code, "message": exc.message},
    ) from exc


@router.get("/status", response_model=WahaStatusResponse)
async def get_waha_status() -> WahaStatusResponse:
    """Return current WhatsApp WAHA session status (never fails on unconfigured/offline)."""
    if not waha_gateway.waha_gateway_base_url():
        return WahaStatusResponse(
            configured=False,
            reachable=False,
            status="UNCONFIGURED",
            error="WhatsApp WAHA gateway URL is not configured",
        )
    try:
        data = await waha_gateway.get_status()
        return _to_status_response(data)
    except WahaGatewayError as exc:
        return WahaStatusResponse(
            configured=True,
            reachable=False,
            status="UNREACHABLE",
            error=exc.message,
        )


@router.post("/session/start", response_model=WahaStatusResponse)
async def start_waha_session() -> WahaStatusResponse:
    """Create or start the WAHA session so a QR code can be scanned."""
    try:
        data = await waha_gateway.start_session()
        return _to_status_response(data)
    except WahaGatewayError as exc:
        _raise_http(exc)


@router.post("/session/restart", response_model=WahaStatusResponse)
async def restart_waha_session() -> WahaStatusResponse:
    """Restart the WAHA session."""
    try:
        data = await waha_gateway.restart_session()
        return _to_status_response(data)
    except WahaGatewayError as exc:
        _raise_http(exc)


@router.post("/session/logout", response_model=WahaStatusResponse)
async def logout_waha_session() -> WahaStatusResponse:
    """Log out of the active WAHA WhatsApp session."""
    try:
        data = await waha_gateway.logout_session()
        return _to_status_response(data)
    except WahaGatewayError as exc:
        _raise_http(exc)


@router.get("/qr", response_model=WahaQrResponse)
async def get_waha_qr() -> WahaQrResponse:
    """Fetch the current WAHA QR code image as a data URI."""
    try:
        data = await waha_gateway.get_qr()
        return WahaQrResponse(
            session=str(data.get("session") or "default"),
            qr_data_uri=str(data.get("qr_data_uri") or ""),
            mimetype=str(data.get("mimetype") or "image/png"),
        )
    except WahaGatewayError as exc:
        _raise_http(exc)


@router.post("/chats/sync", response_model=WahaChatSyncResponse)
async def sync_waha_chats(
    limit: int = Query(default=20, ge=1, le=50),
    session: AsyncSession = Depends(get_session),
) -> WahaChatSyncResponse:
    """Fetch recent WhatsApp chats (default 20, >= 10) from WAHA and sync into core."""
    try:
        return await waha_gateway.sync_recent_chats(session, limit=limit)
    except WahaGatewayError as exc:
        _raise_http(exc)
