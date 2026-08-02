import pytest

from pulseboard.db import get_db
from pulseboard.services import rebuild_hourly_aggregates


@pytest.mark.asyncio
async def test_health(app_client):
    client, _, _ = app_client
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_register_login_project_ingest_metrics(app_client):
    client, fake, app = app_client

    register = await client.post(
        "/auth/register",
        json={"email": "dev@example.com", "password": "password123", "full_name": "Dev"},
    )
    assert register.status_code == 201

    token = await client.post(
        "/auth/token",
        json={"email": "dev@example.com", "password": "password123"},
    )
    assert token.status_code == 200
    access = token.json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}

    project = await client.post("/projects", json={"name": "Mobile App"}, headers=headers)
    assert project.status_code == 201
    project_id = project.json()["id"]

    key = await client.post(
        f"/projects/{project_id}/api-keys",
        json={"name": "prod"},
        headers=headers,
    )
    assert key.status_code == 201
    api_key = key.json()["api_key"]
    assert api_key.startswith("pb_")

    ingest = await client.post(
        "/ingest",
        headers={"X-API-Key": api_key},
        json={
            "events": [
                {
                    "event": "page_view",
                    "distinct_id": "user-1",
                    "properties": {"path": "/home"},
                    "idempotency_key": "evt-1",
                },
                {
                    "event": "page_view",
                    "distinct_id": "user-2",
                    "properties": {"path": "/pricing"},
                    "idempotency_key": "evt-2",
                },
            ]
        },
    )
    assert ingest.status_code == 202
    assert len(ingest.json()) == 2
    assert fake.published

    replay = await client.post(
        "/ingest",
        headers={"X-API-Key": api_key},
        json={
            "events": [
                {
                    "event": "page_view",
                    "distinct_id": "user-1",
                    "properties": {"path": "/home"},
                    "idempotency_key": "evt-1",
                }
            ]
        },
    )
    assert replay.status_code == 202
    assert replay.json() == []

    gen = app.dependency_overrides[get_db]()
    session = await gen.__anext__()
    try:
        updated = await rebuild_hourly_aggregates(session)
        assert updated >= 1
    finally:
        await gen.aclose()

    metrics = await client.get(
        f"/projects/{project_id}/metrics/page_view",
        headers=headers,
    )
    assert metrics.status_code == 200
    body = metrics.json()
    assert body["event_name"] == "page_view"
    assert sum(p["event_count"] for p in body["points"]) == 2
