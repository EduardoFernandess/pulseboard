# Deployment

## Environment

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | JWT signing key |
| `DATABASE_URL` | Async SQLAlchemy URL (`postgresql+asyncpg://…`) |
| `REDIS_URL` | Redis connection |
| `CORS_ORIGINS` | Comma-separated browser origins |
| `ACCESS_TOKEN_MINUTES` | JWT lifetime |
| `INGEST_RATE_LIMIT_PER_MINUTE` | Per-project/client ingest throttle |

## Topology

Run one API service and one aggregation worker sharing Postgres and Redis.

## Targets

- **Docker VPS:** `docker compose up --build -d`
- **Railway/Render:** web (`uvicorn pulseboard.main:app`) + worker (`python -m pulseboard.worker`) + managed Postgres/Redis
- **AWS:** ECS/Fargate services, RDS, ElastiCache, ALB

## Production considerations

- Rotate API keys and store only hashes
- Keep ingest idempotency keys for at-least-once SDK retries
- Scale workers independently when aggregate lag grows
- Put TLS termination in front of uvicorn
