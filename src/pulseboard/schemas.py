from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class UserOut(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str

    model_config = {"from_attributes": True}


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class ProjectOut(BaseModel):
    id: UUID
    name: str
    slug: str

    model_config = {"from_attributes": True}


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ApiKeyOut(BaseModel):
    id: UUID
    name: str
    key_prefix: str
    api_key: str | None = None

    model_config = {"from_attributes": True}


class EventIn(BaseModel):
    event: str = Field(min_length=1, max_length=120)
    distinct_id: str = Field(min_length=1, max_length=255)
    properties: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime | None = None
    idempotency_key: str | None = Field(default=None, max_length=120)


class EventBatchIn(BaseModel):
    events: list[EventIn] = Field(min_length=1, max_length=500)


class EventOut(BaseModel):
    id: UUID
    event_name: str
    distinct_id: str
    properties: dict[str, Any]
    occurred_at: datetime
    received_at: datetime

    model_config = {"from_attributes": True}


class MetricPoint(BaseModel):
    bucket_start: datetime
    event_count: int
    unique_users: int


class MetricsOut(BaseModel):
    project_id: UUID
    event_name: str
    points: list[MetricPoint]
