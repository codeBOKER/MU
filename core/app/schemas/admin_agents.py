"""Request/response schemas for agents and personas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    instructions: str = ""


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    instructions: str | None = None
    enabled_tools: dict[str, bool] | None = None
    tool_config: dict[str, dict] | None = None


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    instructions: str
    enabled_tools: dict[str, bool]
    tool_config: dict[str, dict]
    is_default: bool
    created_at: datetime
    updated_at: datetime


class AgentListResponse(BaseModel):
    items: list[AgentResponse]


class PersonaCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    style_prompt: str = ""


class PersonaUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    style_prompt: str | None = None


class PersonaResponse(BaseModel):
    id: uuid.UUID
    name: str
    style_prompt: str
    is_default: bool
    created_at: datetime
    updated_at: datetime


class PersonaListResponse(BaseModel):
    items: list[PersonaResponse]


class PersonaAssignmentRequest(BaseModel):
    persona_id: uuid.UUID


class PersonaAssignmentResponse(BaseModel):
    persona_id: uuid.UUID
    persona_name: str


class AgentAssignmentRequest(BaseModel):
    agent_id: uuid.UUID


class AgentAssignmentResponse(BaseModel):
    agent_id: uuid.UUID
    agent_name: str
