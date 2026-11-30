import asyncio
import hashlib
import hmac
import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Annotated

import sentry_sdk
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request

from app.core.config import settings

if settings.sentry_dsn:
    sentry_sdk.init(dsn=settings.sentry_dsn, traces_sample_rate=0.1)

from app.handlers.inbound import CHANNEL, process_event  # noqa: E402
from app.services.chats import fetch_recent_chats  # noqa: E402
from app.services.core_client import CoreClient  # noqa: E402
from app.services.dedup import DedupStore  # noqa: E402
from app.services.sender import (  # noqa: E402
    SendError,
    SendRequest,
    send_canonical,
)
from app.services.waha_client import WahaClient, WahaError  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

core_client: CoreClient | None = None
waha_client: WahaClient | None = None
dedup_store: DedupStore | None = None
_background_tasks: set[asyncio.Task] = set()


async def _ensure_session_with_retry(waha: WahaClient) -> None:
    delays = (0, 2, 5, 10, 20, 30, 60)
    for delay in delays:
        if delay:
            await asyncio.sleep(delay)
        try:
            await waha.ensure_session(
                settings.waha_webhook_url or "", settings.waha_webhook_hmac_key
            )
            return
        except Exception as exc:
            logger.warning("Could not create WAHA session yet: %s", exc)
    logger.error(
        "WAHA session setup gave up — create it manually or check WAHA_API_KEY/"
        "WAHA_WEBHOOK_URL"
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    global core_client, waha_client, dedup_store
    core_client = CoreClient(
        base_url=settings.core_url, api_key=settings.internal_api_key
    )
    waha_client = WahaClient(
        base_url=settings.waha_base_url,
        api_key=settings.waha_api_key,
        session=settings.waha_session,
        timeout=settings.waha_request_timeout,
        media_timeout=settings.waha_media_timeout,
        voice_convert=settings.waha_voice_convert,
        max_media_bytes=settings.max_media_bytes,
    )
    dedup_store = DedupStore(
        settings.waha_dedup_db_path, settings.dedup_ttl_seconds
    )

    if settings.waha_auto_start_session and settings.waha_webhook_url:
        task = asyncio.create_task(_ensure_session_with_retry(waha_client))
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

    logger.info(
        "HALA WAHA gateway started — core=%s waha=%s session=%s",
        settings.core_url,
        settings.waha_base_url,
        settings.waha_session,
    )
    yield
    for task in list(_background_tasks):
        task.cancel()
    if waha_client:
        await waha_client.close()
    if core_client:
        await core_client.close()


app = FastAPI(
    title="HALA WAHA Gateway",
    description="Stateless WAHA (GOWS) WhatsApp channel adapter",
    version="0.1.0",
    lifespan=lifespan,
)


def get_core() -> CoreClient:
    if core_client is None:
        raise RuntimeError("CoreClient not initialized")
    return core_client


def get_waha() -> WahaClient:
    if waha_client is None:
        raise RuntimeError("WahaClient not initialized")
    return waha_client


def get_dedup() -> DedupStore:
    if dedup_store is None:
        raise RuntimeError("DedupStore not initialized")
    return dedup_store


async def verify_internal_key(
    x_internal_api_key: Annotated[str | None, Header()] = None,
) -> None:
    """Shared secret between core and gateway. Open when unset in local dev."""
    if settings.internal_api_key and x_internal_api_key != settings.internal_api_key:
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHORIZED", "message": "Invalid internal API key"},
        )


def verify_webhook(
    raw_body: bytes, signature: str | None, algorithm: str | None
) -> bool:
    """Verify WAHA's HMAC-SHA512 signature over the RAW webhook body."""
    if not settings.waha_webhook_hmac_key:
        return True
    if not signature:
        return False
    algo = (algorithm or "sha512").strip().lower().replace("-", "")
    if algo not in ("sha512", "sha256"):
        return False
    signature = (
        signature.strip().lower().removeprefix("sha512=").removeprefix("sha256=")
    )
    expected = hmac.new(
        settings.waha_webhook_hmac_key.encode(),
        raw_body,
        getattr(hashlib, algo),
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


@app.post("/webhook")
async def webhook(
    request: Request,
    x_webhook_hmac: Annotated[str | None, Header()] = None,
    x_webhook_hmac_algorithm: Annotated[str | None, Header()] = None,
):
    raw_body = await request.body()
    if not verify_webhook(raw_body, x_webhook_hmac, x_webhook_hmac_algorithm):
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHORIZED", "message": "Invalid webhook signature"},
        )
    try:
        event = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_JSON", "message": "Webhook body is not JSON"},
        ) from exc
    if not isinstance(event, dict):
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_EVENT", "message": "Webhook body must be an object"},
        )

    try:
        status = await process_event(
            event,
            raw_body,
            core=get_core(),
            waha=get_waha(),
            dedup=get_dedup(),
        )
    except Exception as exc:
        logger.exception("WAHA webhook processing failed")
        raise HTTPException(
            status_code=502,
            detail={
                "code": "PROCESSING_FAILED",
                "message": f"Could not process WAHA event: {exc}",
            },
        ) from exc
    return {"status": status}


async def _managed_waha(session_name: str) -> WahaClient:
    runtime = await get_core().waha_runtime()
    return WahaClient(
        base_url=str(runtime["base_url"]),
        api_key=str(runtime["api_key"]),
        session=session_name,
        timeout=settings.waha_request_timeout,
        media_timeout=settings.waha_media_timeout,
        voice_convert=settings.waha_voice_convert,
        max_media_bytes=settings.max_media_bytes,
    )


@app.post("/internal/webhook", dependencies=[Depends(verify_internal_key)])
async def internal_webhook(request: Request):
    """Accept WAHA events forwarded by Core after its HMAC verification."""
    raw_body = await request.body()
    try:
        event = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_JSON", "message": "Webhook body is not JSON"},
        ) from exc
    if not isinstance(event, dict):
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_EVENT", "message": "Webhook body must be an object"},
        )
    session_name = event.get("session")
    if not isinstance(session_name, str) or not session_name.startswith("chasqui_"):
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_SESSION", "message": "Managed WAHA session is required"},
        )
    managed_client = await _managed_waha(session_name)
    try:
        status = await process_event(
            event,
            raw_body,
            core=get_core(),
            waha=managed_client,
            dedup=get_dedup(),
        )
    except Exception as exc:
        logger.exception("Managed WAHA webhook processing failed")
        raise HTTPException(
            status_code=502,
            detail={"code": "PROCESSING_FAILED", "message": "Could not process WAHA event"},
        ) from exc
    finally:
        await managed_client.close()
    return {"status": status}


def _raise_waha_http(exc: WahaError) -> None:
    status_code = exc.status_code if exc.status_code and 400 <= exc.status_code < 600 else 502
    code = "QR_NOT_AVAILABLE" if status_code in (404, 409, 422) else "WAHA_ERROR"
    raise HTTPException(
        status_code=status_code,
        detail={"code": code, "message": exc.message},
    ) from exc


@app.post("/send", dependencies=[Depends(verify_internal_key)])
async def send_message(payload: SendRequest):
    """Canonical outbound contract (ADR-004) — the mirror of the core's /ingest."""
    try:
        if payload.contact.channel_instance_id:
            try:
                session_name = f"chasqui_{uuid.UUID(payload.contact.channel_instance_id).hex}"
            except ValueError as exc:
                raise SendError("INVALID_CHANNEL", 422, "Invalid WhatsApp account identifier") from exc
            managed_client = await _managed_waha(session_name)
            try:
                return await send_canonical(managed_client, payload)
            finally:
                await managed_client.close()
        return await send_canonical(get_waha(), payload)
    except SendError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@app.get("/waha/status", dependencies=[Depends(verify_internal_key)])
async def waha_status():
    """Return current WAHA session status (STOPPED/SCAN_QR_CODE/WORKING/...)."""
    try:
        return await get_waha().get_session_status()
    except WahaError as exc:
        _raise_waha_http(exc)


@app.post("/waha/session/start", dependencies=[Depends(verify_internal_key)])
async def waha_session_start():
    """Create or start the configured WAHA session for QR pairing."""
    try:
        return await get_waha().start_session(
            settings.waha_webhook_url or "", settings.waha_webhook_hmac_key
        )
    except WahaError as exc:
        _raise_waha_http(exc)


@app.post("/waha/session/restart", dependencies=[Depends(verify_internal_key)])
async def waha_session_restart():
    """Restart the configured WAHA session."""
    try:
        return await get_waha().restart_session(
            settings.waha_webhook_url or "", settings.waha_webhook_hmac_key
        )
    except WahaError as exc:
        _raise_waha_http(exc)


@app.post("/waha/session/logout", dependencies=[Depends(verify_internal_key)])
async def waha_session_logout():
    """Log out of the active WAHA WhatsApp session."""
    try:
        return await get_waha().logout_session()
    except WahaError as exc:
        _raise_waha_http(exc)


@app.get("/waha/qr", dependencies=[Depends(verify_internal_key)])
async def waha_qr():
    """Fetch the current WAHA QR code as a base64 data URI."""
    try:
        return await get_waha().get_qr_code()
    except WahaError as exc:
        _raise_waha_http(exc)


@app.get("/waha/chats", dependencies=[Depends(verify_internal_key)])
async def waha_chats(
    limit: int = Query(default=20, ge=1, le=50),
    messages_limit: int = Query(default=20, ge=1, le=50),
    session: str | None = None,
):
    """Fetch at least `limit` recent direct chats and their recent messages."""
    managed_client = None
    selected_waha = get_waha()
    if session and session.startswith("chasqui_"):
        managed_client = await _managed_waha(session)
        selected_waha = managed_client
    try:
        chats = await fetch_recent_chats(
            selected_waha, limit=limit, messages_limit=messages_limit
        )
    except WahaError as exc:
        _raise_waha_http(exc)
    finally:
        if managed_client:
            await managed_client.close()
    return {"chats": chats, "total": len(chats)}


@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "hala-whatsapp-waha", "channel": CHANNEL}
