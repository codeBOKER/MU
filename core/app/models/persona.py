"""Named response styles independent of agent policy and tools."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, Text
from sqlmodel import Field, SQLModel


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Persona(SQLModel, table=True):
    """A named response style that can be combined with any agent."""

    __tablename__ = "personas"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(max_length=120, nullable=False, index=True)
    style_prompt: str = Field(default="", sa_column=Column(Text, nullable=False))
    is_default: bool = Field(default=False, nullable=False)
    created_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)
    updated_at: datetime = Field(default_factory=_utcnow_naive, nullable=False)
