"""WhatsApp Cloud API call bridge to the LiveKit Cloud connector."""

import asyncio
import hashlib
import json
import logging

from livekit import api
from livekit.protocol.agent_dispatch import RoomAgentDispatch

from app.core.config import settings

logger = logging.getLogger(__name__)

_claims: set[str] = set()
_claims_lock = asyncio.Lock()


def create_livekit_client() -> api.LiveKitAPI | None:
    """Create the Cloud connector client when all credentials are configured."""
    if not settings.livekit_configured:
        return None
    return api.LiveKitAPI(
        url=settings.livekit_url,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
    )


async def close_livekit_client(client: api.LiveKitAPI | None) -> None:
    if client is not None:
        await client.aclose()


async def _reject(call) -> None:
    try:
        await call.reject()
    except Exception:
        logger.exception("Could not reject WhatsApp call %s", getattr(call, "id", "?"))


async def handle_call_connect(client: api.LiveKitAPI | None, call) -> None:
    """Accept one incoming Cloud API call and dispatch its voice agent."""
    call_id = str(getattr(call, "id", "") or "")
    if not call_id:
        logger.warning("Ignoring WhatsApp call connect without a call id")
        await _reject(call)
        return

    async with _claims_lock:
        if call_id in _claims:
            logger.info("Ignoring duplicate WhatsApp call connect %s", call_id)
            return
        _claims.add(call_id)

    if client is None or not settings.wa_phone_id:
        logger.warning(
            "WhatsApp call %s rejected: LiveKit Cloud or WA_PHONE_ID is not configured",
            call_id,
        )
        await _reject(call)
        async with _claims_lock:
            _claims.discard(call_id)
        return

    session_description = getattr(call, "session", None)
    sdp = getattr(session_description, "sdp", None)
    caller = getattr(call, "from_user", None)
    wa_id = str(getattr(caller, "wa_id", None) or "") or None
    bsuid = str(getattr(caller, "bsuid", None) or "") or None
    external_id = bsuid or wa_id
    if not sdp or not external_id:
        logger.warning("WhatsApp call %s is missing SDP or caller identity", call_id)
        await _reject(call)
        async with _claims_lock:
            _claims.discard(call_id)
        return

    dispatch_metadata = json.dumps(
        {
            "call_id": call_id,
            "contact": {
                "channel": "whatsapp",
                "external_id": external_id,
                "wa_id": wa_id,
                "display_name": getattr(caller, "name", None),
            },
        },
        separators=(",", ":"),
    )
    room_name = "whatsapp-call-" + hashlib.sha256(call_id.encode()).hexdigest()[:24]

    try:
        await client.connector.accept_whatsapp_call(
            api.AcceptWhatsAppCallRequest(
                whatsapp_phone_number_id=settings.wa_phone_id,
                whatsapp_api_key=settings.wa_token,
                whatsapp_cloud_api_version=settings.wa_calling_api_version,
                whatsapp_call_id=call_id,
                sdp=sdp,
                room_name=room_name,
                agents=[
                    RoomAgentDispatch(
                        agent_name=settings.livekit_agent_name,
                        metadata=dispatch_metadata,
                    )
                ],
                # Hold the caller in ringing until the Gemini session is ready.
                wait_until_answered=True,
            )
        )
        logger.info("WhatsApp live call %s connected through LiveKit", call_id)
    except Exception:
        logger.exception("Could not connect WhatsApp call %s through LiveKit", call_id)
        await _reject(call)
        async with _claims_lock:
            _claims.discard(call_id)


async def handle_call_terminate(client: api.LiveKitAPI | None, call) -> None:
    """Release the LiveKit connector after Meta reports that a caller hung up."""
    call_id = str(getattr(call, "id", "") or "")
    if not call_id:
        return
    async with _claims_lock:
        _claims.discard(call_id)
    if client is None:
        return
    try:
        await client.connector.disconnect_whatsapp_call(
            api.DisconnectWhatsAppCallRequest(
                whatsapp_call_id=call_id,
                disconnect_reason=(
                    api.DisconnectWhatsAppCallRequest.USER_INITIATED
                ),
            )
        )
    except Exception:
        logger.exception("Could not disconnect LiveKit call %s", call_id)
