# PulseBoard Architecture

PulseBoard is an asynchronous product analytics API. Clients authenticate with JWT to manage projects and API keys, then send high-volume product events with API keys. Redis provides rate limiting, hot counters, and pub/sub fan-out to WebSocket subscribers. A background worker rebuilds hourly aggregates from raw events for dashboard queries.

## System overview

```text
SDK / backend clients
        │
   FastAPI (uvicorn)
        │
 ┌──────┴──────┐
PostgreSQL    Redis ── aggregation worker
                 │
            WebSocket clients
```

## Domain model

- **User** — account identity
- **Project** — analytics tenant owned by a user
- **ApiKey** — hashed ingest credentials (`pb_…`)
- **Event** — immutable product events with optional idempotency keys
- **HourlyAggregate** — precomputed counts and unique users per hour/event

## Request flow

1. Register/login issues a JWT.
2. Create a project and API key.
3. `POST /ingest` with `X-API-Key` validates the key, applies Redis rate limits, persists events, increments hot counters, and publishes realtime messages.
4. Worker periodically rebuilds `hourly_aggregates`.
5. `GET /projects/{id}/metrics/{event}` returns aggregate time series.
6. `WS /ws/projects/{id}/live?token=…` streams Redis pub/sub updates.

## Boot sequence

1. Settings load from environment (`DATABASE_URL`, `REDIS_URL`, secrets).
2. FastAPI lifespan prepares the app and closes Redis on shutdown.
3. SQLAlchemy async engine connects with asyncpg (Postgres) or aiosqlite (tests).
4. Container entrypoint waits for Postgres and runs Alembic migrations.
5. API process serves HTTP/WebSocket; worker process loops aggregation jobs.

## Technology choices

| Technology | Why |
|---|---|
| FastAPI + uvicorn | Native async request handling and OpenAPI |
| SQLAlchemy 2 async + Alembic | Typed ORM and migrations |
| Redis | Rate limits, hot counters, live fan-out |
| JWT + API keys | Human auth vs machine ingest credentials |
| Pydantic Settings | Typed configuration |
| Pytest-asyncio | Async API tests |

## Operational notes

Development Compose exposes API on port 8001, Postgres on 5433, Redis on 6380 to avoid colliding with LedgerFlow defaults.
