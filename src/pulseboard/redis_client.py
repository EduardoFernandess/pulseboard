from __future__ import annotations

from redis.asyncio import Redis

from pulseboard.config import get_settings

_redis: Redis | None = None


async def get_redis() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None


async def rate_limit(key: str, limit: int, window_seconds: int = 60) -> bool:
    """Return True if allowed, False if limited."""
    redis = await get_redis()
    pipe = redis.pipeline()
    bucket = f"rl:{key}"
    pipe.incr(bucket)
    pipe.expire(bucket, window_seconds)
    count, _ = await pipe.execute()
    return int(count) <= limit


async def publish_metric(project_id: str, payload: str) -> None:
    redis = await get_redis()
    await redis.publish(f"metrics:{project_id}", payload)


async def incr_hot_counter(project_id: str, event_name: str) -> int:
    redis = await get_redis()
    key = f"hot:{project_id}:{event_name}"
    value = await redis.incr(key)
    await redis.expire(key, 3600)
    return int(value)
