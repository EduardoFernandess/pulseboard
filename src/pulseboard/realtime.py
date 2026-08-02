from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt

from pulseboard.config import get_settings
from pulseboard.db import SessionLocal
from pulseboard.models import Project, User
from pulseboard.redis_client import get_redis

router = APIRouter()


async def _authorize(websocket: WebSocket, project_id: str) -> bool:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return False
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
        user_id = payload.get("sub")
    except JWTError:
        await websocket.close(code=4401)
        return False
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        project = await db.get(Project, project_id)
        if user is None or project is None or str(project.owner_id) != str(user.id):
            await websocket.close(code=4403)
            return False
    return True


@router.websocket("/ws/projects/{project_id}/live")
async def live_metrics(websocket: WebSocket, project_id: str) -> None:
    await websocket.accept()
    if not await _authorize(websocket, project_id):
        return
    redis = await get_redis()
    pubsub = redis.pubsub()
    channel = f"metrics:{project_id}"
    await pubsub.subscribe(channel)
    try:
        while True:
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message and message.get("type") == "message":
                data = message.get("data")
                await websocket.send_text(data if isinstance(data, str) else data.decode())
            else:
                await asyncio.sleep(0.05)
                try:
                    await asyncio.wait_for(websocket.receive_text(), timeout=0.01)
                except TimeoutError:
                    pass
                except WebSocketDisconnect:
                    break
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
