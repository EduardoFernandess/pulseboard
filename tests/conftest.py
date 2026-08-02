from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from pulseboard.db import Base, get_db
from pulseboard.main import create_app
from pulseboard import redis_client


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, int] = {}
        self.published: list[tuple[str, str]] = []

    async def incr(self, key: str) -> int:
        self.store[key] = self.store.get(key, 0) + 1
        return self.store[key]

    async def expire(self, key: str, _: int) -> bool:
        return True

    def pipeline(self):
        return FakePipeline(self)

    async def publish(self, channel: str, payload: str) -> int:
        self.published.append((channel, payload))
        return 1

    async def aclose(self) -> None:
        return None


class FakePipeline:
    def __init__(self, redis: FakeRedis) -> None:
        self.redis = redis
        self.ops: list[tuple] = []

    def incr(self, key: str):
        self.ops.append(("incr", key))
        return self

    def expire(self, key: str, ttl: int):
        self.ops.append(("expire", key, ttl))
        return self

    async def execute(self):
        results = []
        for op in self.ops:
            if op[0] == "incr":
                results.append(await self.redis.incr(op[1]))
            else:
                results.append(True)
        return results


@pytest_asyncio.fixture
async def app_client(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    fake = FakeRedis()

    async def override_db():
        async with session_factory() as session:
            yield session

    async def fake_get_redis():
        return fake

    monkeypatch.setattr(redis_client, "get_redis", fake_get_redis)
    monkeypatch.setattr(redis_client, "_redis", fake)

    app = create_app()
    app.dependency_overrides[get_db] = override_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake, app

    await engine.dispose()


@pytest.fixture
def anyio_backend():
    return "asyncio"
