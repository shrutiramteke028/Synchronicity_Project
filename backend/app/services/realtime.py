from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import uuid4

from fastapi import WebSocket
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_membership
from app.models import User


class FamilyConnectionManager:
    """Tracks live sockets by family and broadcasts only within that family."""

    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._socket_families: dict[WebSocket, int] = {}
        self._family_sequences: dict[int, int] = defaultdict(int)

    async def connect(self, websocket: WebSocket, family_id: int) -> None:
        await websocket.accept()
        self._connections[family_id].add(websocket)
        self._socket_families[websocket] = family_id

    def disconnect(self, websocket: WebSocket) -> None:
        family_id = self._socket_families.pop(websocket, None)
        if family_id is None:
            return
        sockets = self._connections.get(family_id)
        if sockets is None:
            return
        sockets.discard(websocket)
        if not sockets:
            self._connections.pop(family_id, None)

    async def broadcast(self, family_id: int, event: dict[str, Any]) -> None:
        self._family_sequences[family_id] += 1
        envelope = {
            'event_id': str(uuid4()),
            'sequence': self._family_sequences[family_id],
            'schema_version': 1,
            **event,
        }
        sockets = tuple(self._connections.get(family_id, ()))
        stale: list[WebSocket] = []
        for websocket in sockets:
            try:
                await websocket.send_json(envelope)
            except Exception:
                stale.append(websocket)
        for websocket in stale:
            self.disconnect(websocket)

    def connection_count(self, family_id: int) -> int:
        return len(self._connections.get(family_id, ()))


family_connections = FamilyConnectionManager()


def family_id_for_user(db: Session, user_id: int) -> int | None:
    membership = get_current_membership(db, user_id)
    return membership.family_id if membership is not None else None


async def broadcast_user_availability(db: Session, user: User, *, source: str) -> None:
    family_id = family_id_for_user(db, user.id)
    if family_id is None:
        return
    await family_connections.broadcast(
        family_id,
        {
            'type': 'availability.updated',
            'source': source,
            'member': {
                'user_id': user.id,
                'name': user.name,
                'current_timezone': user.current_timezone,
                'availability': user.availability.value,
                'emergency_busy': user.emergency_busy,
                'sleep_start_minutes': user.sleep_start_minutes,
                'sleep_end_minutes': user.sleep_end_minutes,
            },
        },
    )
