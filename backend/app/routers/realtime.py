from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from sqlalchemy import select

from app.core.config import get_settings
from app.core.dependencies import get_current_membership
from app.db.database import SessionLocal
from app.models import FamilyMember, User
from app.services.realtime import family_connections

router = APIRouter(tags=['realtime'])


def _user_id_from_token(token: str | None) -> int | None:
    if not token:
        return None
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[get_settings().jwt_algorithm],
        )
        return int(payload.get('sub'))
    except (JWTError, TypeError, ValueError):
        return None


def _family_for_user(user_id: int) -> tuple[int, User] | None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.id == user_id))
        membership = get_current_membership(db, user_id)
        if user is None or membership is None:
            return None
        return membership.family_id, user


@router.websocket('/ws/family')
async def family_websocket(websocket: WebSocket) -> None:
    user_id = _user_id_from_token(websocket.query_params.get('token'))
    authorized = _family_for_user(user_id) if user_id is not None else None
    if authorized is None:
        await websocket.close(code=1008, reason='Authentication and family membership required')
        return

    family_id, user = authorized
    await family_connections.connect(websocket, family_id, user.id)
    try:
        await websocket.send_json({
            'type': 'connection.ready',
            'family_id': family_id,
            'user_id': user.id,
        })
        while True:
            # Client messages are intentionally limited to a heartbeat/keepalive.
            message = await websocket.receive_json()
            if isinstance(message, dict) and message.get('type') == 'ping':
                await websocket.send_json({'type': 'pong'})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        family_connections.disconnect(websocket)
