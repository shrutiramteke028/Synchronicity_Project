from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import Family, FamilyMember, LiveLocation, User, UserRole


@pytest.fixture
def location_client(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        alice = User(name='Alice', email='alice-location@example.com', password_hash=hash_password('password123'))
        bob = User(name='Bob', email='bob-location@example.com', password_hash=hash_password('password123'))
        eve = User(name='Eve', email='eve-location@example.com', password_hash=hash_password('password123'))
        db.add_all([alice, bob, eve])
        db.commit()
        for user in (alice, bob, eve):
            db.refresh(user)
        family = Family(name='Location Family', creator_id=alice.id)
        other = Family(name='Other Location Family', creator_id=eve.id)
        db.add_all([family, other])
        db.commit()
        db.refresh(family)
        db.refresh(other)
        db.add_all([
            FamilyMember(family_id=family.id, user_id=alice.id, role=UserRole.ADMIN),
            FamilyMember(family_id=family.id, user_id=bob.id, role=UserRole.MEMBER),
            FamilyMember(family_id=other.id, user_id=eve.id, role=UserRole.ADMIN),
        ])
        db.commit()
        ids = {'alice': alice.id, 'bob': bob.id, 'eve': eve.id, 'family': family.id}

    def override_get_db():
        with TestingSession() as db:
            yield db

    monkeypatch.setattr('app.services.notification_service._send_token', lambda *args, **kwargs: True)
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    tokens = {key: {'Authorization': f'Bearer {create_access_token(str(value))}'} for key, value in ids.items() if key != 'family'}
    yield client, tokens, ids, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_location_lifecycle_is_family_scoped_and_stop_clears_coordinates(location_client, monkeypatch):
    client, tokens, ids, TestingSession = location_client
    published = []

    async def capture(family_id, event):
        published.append((family_id, event))

    monkeypatch.setattr('app.routers.location_sharing._broadcast', capture)
    assert client.post('/location-sharing/start', headers=tokens['alice']).status_code == 200
    update = client.post(
        '/location-sharing/update',
        headers=tokens['alice'],
        json={'latitude': 19.0760, 'longitude': 72.8777},
    )
    assert update.status_code == 200
    visible = client.get('/location-sharing/family', headers=tokens['bob'])
    assert visible.status_code == 200
    assert visible.json()['locations'][0]['user_id'] == ids['alice']
    assert visible.json()['locations'][0]['latitude'] == 19.076
    assert client.get('/location-sharing/family', headers=tokens['eve']).json()['locations'] == []

    stopped = client.post('/location-sharing/stop', headers=tokens['alice'])
    assert stopped.status_code == 200
    assert stopped.json() == {'is_sharing': False, 'last_updated': None, 'latitude': None, 'longitude': None}
    assert client.get('/location-sharing/family', headers=tokens['bob']).json()['locations'] == []
    with TestingSession() as db:
        row = db.scalar(select(LiveLocation).where(LiveLocation.user_id == ids['alice']))
        assert row is not None and row.is_sharing is False
        assert row.latitude is None and row.longitude is None and row.last_updated is None
    assert [event['type'] for _family, event in published] == [
        'location.sharing_started', 'location.updated', 'location.sharing_stopped'
    ]
    assert all(family_id == ids['family'] for family_id, _event in published)


def test_location_requires_start_and_rejects_invalid_coordinates(location_client):
    client, tokens, _ids, _TestingSession = location_client
    not_started = client.post(
        '/location-sharing/update',
        headers=tokens['alice'],
        json={'latitude': 0, 'longitude': 0},
    )
    assert not_started.status_code == 409
    invalid = client.post(
        '/location-sharing/update',
        headers=tokens['alice'],
        json={'latitude': 91, 'longitude': 0},
    )
    assert invalid.status_code == 422
    assert client.get('/location-sharing/status', headers=tokens['eve']).json()['is_sharing'] is False


def test_location_timezone_lookup_is_authenticated_and_does_not_change_saved_timezone(location_client, monkeypatch):
    client, tokens, _ids, TestingSession = location_client
    monkeypatch.setattr('app.routers.location_sharing.timezone_for_coordinates', lambda _lat, _lon: 'Asia/Kolkata')
    response = client.post(
        '/location-sharing/timezone',
        headers=tokens['alice'],
        json={'latitude': 19.0760, 'longitude': 72.8777},
    )
    assert response.status_code == 200
    assert response.json()['timezone'] == 'Asia/Kolkata'
    assert response.json()['changed'] is True

    with TestingSession() as db:
        user = db.scalar(select(User).where(User.email == 'alice-location@example.com'))
        assert user is not None and user.current_timezone == 'UTC'


def test_stale_status_hides_coordinates_but_keeps_sharing_state(location_client, monkeypatch):
    client, tokens, ids, TestingSession = location_client
    assert client.post('/location-sharing/start', headers=tokens['alice']).status_code == 200
    with TestingSession() as db:
        row = db.scalar(select(LiveLocation).where(LiveLocation.user_id == ids['alice']))
        assert row is not None
        row.latitude = 19.0760
        row.longitude = 72.8777
        row.last_updated = datetime.now(timezone.utc) - timedelta(hours=2)
        db.commit()
    status = client.get('/location-sharing/status', headers=tokens['alice'])
    assert status.status_code == 200
    assert status.json()['is_sharing'] is True
    assert status.json()['latitude'] is None
    assert status.json()['longitude'] is None
