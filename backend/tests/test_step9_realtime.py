import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import app
from app.routers import availability, realtime
from app.services.realtime import FamilyConnectionManager


class FakeWebSocket:
    def __init__(self):
        self.accepted = False
        self.events = []
        self.fail = False

    async def accept(self):
        self.accepted = True

    async def send_json(self, event):
        if self.fail:
            raise RuntimeError('disconnected')
        self.events.append(event)


def test_connection_manager_isolates_families_and_cleans_stale_sockets():
    asyncio.run(_test_connection_manager_isolates_families_and_cleans_stale_sockets())


async def _test_connection_manager_isolates_families_and_cleans_stale_sockets():
    manager = FamilyConnectionManager()
    family_a = FakeWebSocket()
    family_b = FakeWebSocket()
    stale = FakeWebSocket()
    await manager.connect(family_a, 1)
    await manager.connect(family_b, 2)
    await manager.connect(stale, 1)

    await manager.broadcast(1, {'type': 'availability.updated'})
    assert len(family_a.events) == 1
    assert family_b.events == []

    stale.fail = True
    await manager.broadcast(1, {'type': 'availability.updated'})
    assert manager.connection_count(1) == 1

    manager.disconnect(family_a)
    manager.disconnect(family_b)
    assert manager.connection_count(1) == 0
    assert manager.connection_count(2) == 0


def test_websocket_requires_valid_authenticated_family_member(monkeypatch):
    client = TestClient(app)
    token = create_access_token('41')
    monkeypatch.setattr(realtime, '_family_for_user', lambda user_id: (7, SimpleNamespace(id=user_id)))

    with client.websocket_connect(f'/ws/family?token={token}') as websocket:
        assert websocket.receive_json() == {
            'type': 'connection.ready',
            'family_id': 7,
            'user_id': 41,
        }


def test_websocket_rejects_invalid_token():
    client = TestClient(app)
    with pytest.raises(Exception):
        with client.websocket_connect('/ws/family?token=invalid-token'):
            pass


def test_availability_update_publishes_after_commit(monkeypatch):
    published = []

    async def fake_publish(db, user, *, source):
        published.append((user.id, source, user.availability.value))

    monkeypatch.setattr(availability, 'broadcast_user_availability', fake_publish)
    from app.db.database import Base, get_db
    from app.models import User
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.core.security import hash_password

    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        user = User(name='Realtime', email='realtime@example.com', password_hash=hash_password('password123'))
        db.add(user)
        db.commit()
        user_id = user.id

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        token = create_access_token(str(user_id))
        response = client.patch(
            '/availability/me',
            headers={'Authorization': f'Bearer {token}'},
            json={'availability': 'BUSY'},
        )
        assert response.status_code == 200
        assert published == [(user_id, 'availability', 'BUSY')]
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_emergency_state_publisher_includes_emergency_busy(monkeypatch):
    from app.models import AvailabilityStatus
    from app.services import realtime as realtime_service

    class FakeDb:
        def scalar(self, _query):
            return SimpleNamespace(family_id=9)

    events = []

    async def capture(family_id, event):
        events.append((family_id, event))

    monkeypatch.setattr(realtime_service.family_connections, 'broadcast', capture)
    user = SimpleNamespace(
        id=12,
        name='Emergency Member',
        current_timezone='UTC',
        availability=AvailabilityStatus.AVAILABLE,
        emergency_busy=True,
        sleep_start_minutes=None,
        sleep_end_minutes=None,
    )

    import asyncio
    asyncio.run(realtime_service.broadcast_user_availability(FakeDb(), user, source='emergency'))
    assert events[0][0] == 9
    assert events[0][1]['type'] == 'availability.updated'
    assert events[0][1]['source'] == 'emergency'
    assert events[0][1]['member']['emergency_busy'] is True
