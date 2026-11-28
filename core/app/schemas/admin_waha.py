"""Schemas for admin WhatsApp WAHA session pairing and chat sync."""

import uuid
from datetime import datetime

from pydantic import BaseModel


class WahaStatusResponse(BaseModel):
    configured: bool
    reachable: bool
    session: str | None = None
    status: str
    exists: bool = False
    me: dict | None = None
    error: str | None = None


class WahaQrResponse(BaseModel):
    session: str
    qr_data_uri: str
    mimetype: str = "image/png"


class WahaSyncedMessagePreview(BaseModel):
    direction: str
    type: str
    text: str | None = None
    created_at: datetime


class WahaSyncedChatItem(BaseModel):
    contact_id: uuid.UUID
    external_id: str
    wa_id: str | None = None
    display_name: str | None = None
    message_count: int
    new_messages: int
    last_message: WahaSyncedMessagePreview | None = None


class WahaChatSyncResponse(BaseModel):
    fetched_chats: int
    synced_messages: int
    chats: list[WahaSyncedChatItem]
