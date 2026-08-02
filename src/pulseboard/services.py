from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pulseboard.auth import hash_password, verify_password
from pulseboard.models import ApiKey, Event, HourlyAggregate, Project, User
from pulseboard.redis_client import incr_hot_counter, publish_metric
from pulseboard.schemas import EventIn


def slugify(value: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in value).strip("-")
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned or "project"


def hour_bucket(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


async def register_user(db: AsyncSession, *, email: str, password: str, full_name: str) -> User:
    existing = await db.scalar(select(User).where(User.email == email.lower()))
    if existing:
        raise ValueError("email_taken")
    user = User(
        email=email.lower(),
        full_name=full_name,
        hashed_password=hash_password(password),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def authenticate_user(db: AsyncSession, *, email: str, password: str) -> User | None:
    user = await db.scalar(select(User).where(User.email == email.lower()))
    if user is None or not verify_password(password, user.hashed_password):
        return None
    return user


async def create_project(db: AsyncSession, *, owner: User, name: str) -> Project:
    base = slugify(name)
    slug = base
    index = 1
    while await db.scalar(select(Project).where(Project.slug == slug)):
        slug = f"{base}-{index}"
        index += 1
    project = Project(owner_id=owner.id, name=name, slug=slug)
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return project


async def create_api_key(db: AsyncSession, *, project: Project, name: str) -> tuple[ApiKey, str]:
    raw = ApiKey.generate_raw_key()
    key = ApiKey(
        project_id=project.id,
        name=name,
        key_prefix=raw[:12],
        key_hash=hash_password(raw),
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)
    return key, raw


async def ingest_events(
    db: AsyncSession,
    *,
    project: Project,
    events: list[EventIn],
) -> list[Event]:
    created: list[Event] = []
    for item in events:
        if item.idempotency_key:
            existing = await db.scalar(
                select(Event).where(
                    Event.project_id == project.id,
                    Event.idempotency_key == item.idempotency_key,
                )
            )
            if existing is not None:
                continue
        occurred = item.occurred_at or datetime.now(UTC)
        if occurred.tzinfo is None:
            occurred = occurred.replace(tzinfo=UTC)
        event = Event(
            project_id=project.id,
            event_name=item.event,
            distinct_id=item.distinct_id,
            properties=item.properties,
            idempotency_key=item.idempotency_key,
            occurred_at=occurred,
        )
        db.add(event)
        created.append(event)
        hot = await incr_hot_counter(str(project.id), item.event)
        await publish_metric(
            str(project.id),
            json.dumps(
                {
                    "type": "event",
                    "event": item.event,
                    "hot_count": hot,
                    "occurred_at": occurred.isoformat(),
                }
            ),
        )
    await db.commit()
    for event in created:
        await db.refresh(event)
    return created


async def list_metrics(
    db: AsyncSession,
    *,
    project_id: UUID,
    event_name: str,
    hours: int = 24,
) -> list[HourlyAggregate]:
    since = hour_bucket(datetime.now(UTC)) - timedelta(hours=hours)
    result = await db.execute(
        select(HourlyAggregate)
        .where(
            HourlyAggregate.project_id == project_id,
            HourlyAggregate.event_name == event_name,
            HourlyAggregate.bucket_start >= since,
        )
        .order_by(HourlyAggregate.bucket_start)
    )
    return list(result.scalars().all())


async def rebuild_hourly_aggregates(db: AsyncSession) -> int:
    events = (await db.execute(select(Event))).scalars().all()
    buckets: dict[tuple, set[str]] = {}
    counts: dict[tuple, int] = {}
    for event in events:
        key = (event.project_id, event.event_name, hour_bucket(event.occurred_at))
        counts[key] = counts.get(key, 0) + 1
        buckets.setdefault(key, set()).add(event.distinct_id)

    updated = 0
    for (project_id, event_name, bucket), count in counts.items():
        uniques = len(buckets[(project_id, event_name, bucket)])
        existing = await db.scalar(
            select(HourlyAggregate).where(
                HourlyAggregate.project_id == project_id,
                HourlyAggregate.event_name == event_name,
                HourlyAggregate.bucket_start == bucket,
            )
        )
        if existing is None:
            db.add(
                HourlyAggregate(
                    project_id=project_id,
                    event_name=event_name,
                    bucket_start=bucket,
                    event_count=count,
                    unique_users=uniques,
                )
            )
        else:
            existing.event_count = count
            existing.unique_users = uniques
        updated += 1
    await db.commit()
    return updated
