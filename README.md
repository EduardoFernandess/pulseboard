# PulseBoard

PulseBoard is a high-throughput product analytics backend. It accepts batched product events over an authenticated ingest API, maintains hourly aggregates for dashboards, and streams live metric updates over WebSockets.

## What was built

- User registration and JWT authentication
- Projects and hashed API keys for machine ingest
- Batched event ingest with idempotency keys and rate limiting
- Redis hot counters and pub/sub fan-out
- WebSocket live feed per project
- Background aggregation worker
- Alembic migrations, Docker Compose, Pytest suite, OpenAPI docs

## Technologies and why they were chosen

| Technology | Role | Why |
|---|---|---|
| FastAPI | HTTP/WebSocket API | First-class async performance and OpenAPI |
| Uvicorn | ASGI server | Standard FastAPI runtime |
| SQLAlchemy 2 async | Persistence | Typed async ORM |
| Alembic | Migrations | Schema evolution |
| PostgreSQL | Event store | Durable relational storage |
| Redis | Limits, hot counters, pub/sub | Low-latency coordination |
| Pydantic v2 | Validation/settings | Strict request and config models |
| python-jose / passlib | JWT and password/API-key hashing | Common secure defaults |
| Pytest-asyncio + httpx | Testing | Async end-to-end API tests |
| Docker Compose | Local topology | API + worker + Postgres + Redis |
| uv | Packaging | Fast reproducible installs |

## What this project demonstrates

- Separating human JWT auth from machine API-key ingest
- Designing an ingest path for retries (idempotency) and abuse controls (rate limits)
- Combining durable storage with ephemeral realtime channels
- Running an async API process beside a periodic aggregation worker

## Requirements

- Python 3.12+
- uv
- Docker and Docker Compose (recommended)

## Quick start (Docker Compose)

```bash
git clone https://github.com/EduardoFernandess/pulseboard.git
cd pulseboard
cp .env.example .env
docker compose up --build
```

Services:

- API: http://localhost:8001/health
- Docs: http://localhost:8001/docs
- Postgres host port: `5433`
- Redis host port: `6380`

## Local run (API on the host)

```bash
git clone https://github.com/EduardoFernandess/pulseboard.git
cd pulseboard
cp .env.example .env
uv sync --group dev
docker compose up -d db redis
```

Update `.env` for host networking:

```env
DATABASE_URL=postgresql+asyncpg://pulseboard:pulseboard@127.0.0.1:5433/pulseboard
REDIS_URL=redis://127.0.0.1:6380/0
SECRET_KEY=dev-only-change-me-in-production-32chars
```

Migrate and run:

```bash
PYTHONPATH=src uv run alembic upgrade head
PYTHONPATH=src uv run uvicorn pulseboard.main:app --reload --port 8001
```

Worker (second terminal):

```bash
PYTHONPATH=src uv run python -m pulseboard.worker
```

## Demo flow

```bash
# register
curl -s -X POST http://localhost:8001/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@example.com","password":"password123","full_name":"Dev"}'

# login
curl -s -X POST http://localhost:8001/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@example.com","password":"password123"}'
```

Use the access token:

1. `POST /projects` with `Authorization: Bearer …`
2. `POST /projects/{id}/api-keys`
3. `POST /ingest` with `X-API-Key: pb_…` and an events batch
4. `GET /projects/{id}/metrics/page_view`
5. Connect to `ws://localhost:8001/ws/projects/{id}/live?token=…`

Example ingest body:

```json
{
  "events": [
    {
      "event": "page_view",
      "distinct_id": "user-1",
      "properties": {"path": "/home"},
      "idempotency_key": "evt-1"
    }
  ]
}
```

## Tests

```bash
uv sync --group dev
uv run pytest
```

## Lint

```bash
uv run ruff check src tests
```

## Project layout

```text
pulseboard/
├── alembic/                 # migrations
├── docker/                  # container image
├── docs/                    # architecture + deployment
├── src/pulseboard/          # application package
├── tests/
├── docker-compose.yml
└── pyproject.toml
```

## Known limitations

- Aggregate rebuild is periodic, not streaming exactly-once processing
- WebSocket pub/sub is best-effort while connected
- Single-region Compose topology only

## License

MIT
