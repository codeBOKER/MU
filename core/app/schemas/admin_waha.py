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
    channel_id: uuid.UUID | None = None
    qr_data_uri: str
    mimetype: str = "image/png"


class WahaChannelCreate(BaseModel):
    display_name: str | None = None
    request_id: uuid.UUID


class WahaChannelResponse(BaseModel):
    id: uuid.UUID
    session_id: str
    display_name: str
    status: str
    exists: bool = True
    me: dict | None = None
    phone_number: str | None = None
    last_connected_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime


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
