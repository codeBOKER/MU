"""Managed WAHA runtime secrets and account/session records."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class WahaRuntime(SQLModel, table=True):
    """Private credentials for the single Core-managed WAHA container."""

    __tablename__ = "waha_runtime"

    id: int = Field(default=1, primary_key=True)
    api_key: str = Field(max_length=128, nullable=False)
    webhook_secret: str = Field(max_length=128, nullable=False)
    base_url: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)


class WahaChannel(SQLModel, table=True):
    """A WhatsApp account backed by one session in the shared WAHA container."""

    __tablename__ = "waha_channels"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    session_id: str = Field(max_length=80, unique=True, nullable=False)
    creation_key: str | None = Field(default=None, max_length=128, unique=True)
    display_name: str = Field(max_length=255, nullable=False)
    status: str = Field(default="STOPPED", max_length=32, nullable=False, index=True)
    me: dict | None = Field(default=None, sa_column=Column(JSONB, nullable=True))
    last_connected_at: datetime | None = Field(default=None, nullable=True)
    last_error: str | None = Field(default=None, max_length=500)
    is_deleted: bool = Field(default=False, nullable=False, index=True)
    created_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)
    updated_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)
