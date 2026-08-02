from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pulseboard.auth import (
    create_access_token,
    get_current_user,
    get_project_by_api_key,
    get_project_for_user,
)
from pulseboard.config import get_settings
from pulseboard.db import get_db
from pulseboard.models import Project, User
from pulseboard.redis_client import rate_limit
from pulseboard.schemas import (
    ApiKeyCreate,
    ApiKeyOut,
    EventBatchIn,
    EventOut,
    LoginIn,
    MetricPoint,
    MetricsOut,
    ProjectCreate,
    ProjectOut,
    TokenOut,
    UserCreate,
    UserOut,
)
from pulseboard import services

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/auth/register", response_model=UserOut, status_code=201)
async def register(payload: UserCreate, db: AsyncSession = Depends(get_db)) -> User:
    try:
        return await services.register_user(
            db, email=payload.email, password=payload.password, full_name=payload.full_name
        )
    except ValueError as exc:
        if str(exc) == "email_taken":
            raise HTTPException(status_code=400, detail="Email already registered") from exc
        raise


@router.post("/auth/token", response_model=TokenOut)
async def login(payload: LoginIn, db: AsyncSession = Depends(get_db)) -> TokenOut:
    user = await services.authenticate_user(db, email=payload.email, password=payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return TokenOut(access_token=create_access_token(str(user.id)))


@router.get("/auth/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.post("/projects", response_model=ProjectOut, status_code=201)
async def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Project:
    return await services.create_project(db, owner=user, name=payload.name)


@router.get("/projects", response_model=list[ProjectOut])
async def list_projects(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Project]:
    result = await db.execute(select(Project).where(Project.owner_id == user.id))
    return list(result.scalars().all())


@router.post("/projects/{project_id}/api-keys", response_model=ApiKeyOut, status_code=201)
async def create_api_key(
    payload: ApiKeyCreate,
    project: Project = Depends(get_project_for_user),
    db: AsyncSession = Depends(get_db),
) -> ApiKeyOut:
    key, raw = await services.create_api_key(db, project=project, name=payload.name)
    return ApiKeyOut(id=key.id, name=key.name, key_prefix=key.key_prefix, api_key=raw)


@router.post("/ingest", response_model=list[EventOut], status_code=202)
async def ingest(
    payload: EventBatchIn,
    request: Request,
    project: Project = Depends(get_project_by_api_key),
    db: AsyncSession = Depends(get_db),
) -> list[EventOut]:
    settings = get_settings()
    client = request.client.host if request.client else "unknown"
    allowed = await rate_limit(
        f"ingest:{project.id}:{client}",
        settings.ingest_rate_limit_per_minute,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail="Rate limit exceeded")
    events = await services.ingest_events(db, project=project, events=payload.events)
    return [
        EventOut(
            id=e.id,
            event_name=e.event_name,
            distinct_id=e.distinct_id,
            properties=e.properties,
            occurred_at=e.occurred_at,
            received_at=e.received_at,
        )
        for e in events
    ]


@router.get("/projects/{project_id}/metrics/{event_name}", response_model=MetricsOut)
async def metrics(
    event_name: str,
    hours: int = Query(default=24, ge=1, le=168),
    project: Project = Depends(get_project_for_user),
    db: AsyncSession = Depends(get_db),
) -> MetricsOut:
    points = await services.list_metrics(
        db, project_id=project.id, event_name=event_name, hours=hours
    )
    return MetricsOut(
        project_id=project.id,
        event_name=event_name,
        points=[
            MetricPoint(
                bucket_start=p.bucket_start,
                event_count=p.event_count,
                unique_users=p.unique_users,
            )
            for p in points
        ],
    )
