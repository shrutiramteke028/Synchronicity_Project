from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import DeviceToken, Family, FamilyMember, NotificationHistory, User, UserRole
from app.services.notification_service import notify_emergency_change


@pytest.fixture
def notification_client(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        alice = User(name='Alice', email='alice-step11@example.com', password_hash=hash_password('password123'))
        bob = User(name='Bob', email='bob-step11@example.com', password_hash=hash_password('password123'))
        eve = User(name='Eve', email='eve-step11@example.com', password_hash=hash_password('password123'))
        db.add_all([alice, bob, eve])
        db.commit()
        for user in (alice, bob, eve): db.refresh(user)
        family = Family(name='Family A', creator_id=alice.id)
        other = Family(name='Family B', creator_id=eve.id)
        db.add_all([family, other]); db.commit(); db.refresh(family); db.refresh(other)
        db.add_all([
            FamilyMember(family_id=family.id, user_id=alice.id, role=UserRole.ADMIN),
            FamilyMember(family_id=family.id, user_id=bob.id, role=UserRole.MEMBER),
            FamilyMember(family_id=other.id, user_id=eve.id, role=UserRole.ADMIN),
        ])
        db.commit()
        ids = {'alice': alice.id, 'bob': bob.id, 'eve': eve.id, 'family': family.id}
    def override_get_db():
        with TestingSession() as db: yield db
    monkeypatch.setattr('app.services.notification_service._send_token', lambda *args, **kwargs: True)
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    tokens = {key: {'Authorization': f'Bearer {create_access_token(str(value))}'} for key, value in ids.items() if key != 'family'}
    yield client, tokens, ids, TestingSession
    app.dependency_overrides.clear(); Base.metadata.drop_all(engine); engine.dispose()


def test_device_registration_duplicate_update_and_secure_unregistration(notification_client):
    client, tokens, ids, TestingSession = notification_client
    token = 'a' * 32
    assert client.post('/notifications/register-device', headers=tokens['alice'], json={'device_token': token, 'device_platform': 'android'}).status_code == 200
    assert client.post('/notifications/register-device', headers=tokens['alice'], json={'device_token': token, 'device_platform': 'ios'}).status_code == 200
    with TestingSession() as db:
        rows = list(db.scalars(select(DeviceToken).where(DeviceToken.user_id == ids['alice'])).all())
        assert len(rows) == 1 and rows[0].device_platform == 'ios'
    assert client.request('DELETE', '/notifications/unregister-device', headers=tokens['bob'], json={'device_token': token}).status_code == 200
    with TestingSession() as db:
        assert db.scalar(select(DeviceToken).where(DeviceToken.device_token == token)) is not None
    assert client.request('DELETE', '/notifications/unregister-device', headers=tokens['alice'], json={'device_token': token}).status_code == 200


def test_preferences_default_update_and_isolation(notification_client):
    client, tokens, _ids, _ = notification_client
    assert client.get('/notifications/preferences', headers=tokens['alice']).json()['availability_updates'] is True
    updated = client.patch('/notifications/preferences', headers=tokens['alice'], json={'availability_updates': False, 'ai_prediction_suggestions': True}).json()
    assert updated['availability_updates'] is False and updated['ai_prediction_suggestions'] is True
    bob = client.get('/notifications/preferences', headers=tokens['bob']).json()
    assert bob['availability_updates'] is True and bob['ai_prediction_suggestions'] is False


def test_availability_and_emergency_notifications_are_family_scoped_and_not_self_sent(notification_client):
    client, tokens, ids, TestingSession = notification_client
    bob_token = 'b' * 32
    eve_token = 'e' * 32
    client.post('/notifications/register-device', headers=tokens['bob'], json={'device_token': bob_token, 'device_platform': 'android'})
    client.post('/notifications/register-device', headers=tokens['eve'], json={'device_token': eve_token, 'device_platform': 'android'})
    assert client.patch('/availability/me', headers=tokens['alice'], json={'availability': 'BUSY'}).status_code == 200
    assert client.patch('/calendar/emergency', headers=tokens['alice'], json={'emergency_busy': True}).status_code == 200
    with TestingSession() as db:
        rows = list(db.scalars(select(NotificationHistory).where(NotificationHistory.family_id == ids['family'])).all())
        assert {row.user_id for row in rows} == {ids['bob']}
        assert all(row.user_id != ids['alice'] for row in rows)
        assert {row.event_type for row in rows} == {'availability_changed', 'emergency_busy_changed'}
        assert list(db.scalars(select(NotificationHistory).where(NotificationHistory.user_id == ids['eve'])).all()) == []


def test_unauthenticated_device_registration_rejected(notification_client):
    client, *_ = notification_client
    assert client.post('/notifications/register-device', json={'device_token': 'x' * 32, 'device_platform': 'web'}).status_code == 401


def test_emergency_transitions_allow_alternating_states_but_suppress_identical_retry(notification_client):
    client, tokens, ids, TestingSession = notification_client
    client.post('/notifications/register-device', headers=tokens['bob'], json={'device_token': 't' * 32, 'device_platform': 'web'})
    assert client.patch('/calendar/emergency', headers=tokens['alice'], json={'emergency_busy': True}).status_code == 200
    assert client.patch('/calendar/emergency', headers=tokens['alice'], json={'emergency_busy': True}).status_code == 200
    assert client.patch('/calendar/emergency', headers=tokens['alice'], json={'emergency_busy': False}).status_code == 200
    assert client.patch('/calendar/emergency', headers=tokens['alice'], json={'emergency_busy': True}).status_code == 200
    with TestingSession() as db:
        rows = list(db.scalars(select(NotificationHistory).where(
            NotificationHistory.user_id == ids['bob'],
            NotificationHistory.event_type == 'emergency_busy_changed',
        )).all())
        assert [row.entity_id for row in rows] == [f"{ids['alice']}:1", f"{ids['alice']}:0", f"{ids['alice']}:1"]


def test_token_cannot_be_claimed_by_another_account(notification_client):
    client, tokens, _ids, _ = notification_client
    token = 'ownership-' + ('z' * 22)
    assert client.post('/notifications/register-device', headers=tokens['alice'], json={'device_token': token, 'device_platform': 'web'}).status_code == 200
    assert client.post('/notifications/register-device', headers=tokens['bob'], json={'device_token': token, 'device_platform': 'web'}).status_code == 409


def test_failed_delivery_can_retry_same_event_state(notification_client, monkeypatch):
    client, tokens, ids, TestingSession = notification_client
    token = 'retry-' + ('r' * 26)
    client.post('/notifications/register-device', headers=tokens['bob'], json={'device_token': token, 'device_platform': 'web'})
    monkeypatch.setattr('app.services.notification_service._send_token', lambda *args, **kwargs: False)
    assert client.patch('/calendar/emergency', headers=tokens['alice'], json={'emergency_busy': True}).status_code == 200
    monkeypatch.setattr('app.services.notification_service._send_token', lambda *args, **kwargs: True)
    # Retry the same state directly after the first delivery failed. This is
    # intentionally a service-level retry, not a second API state transition.
    with TestingSession() as db:
        alice = db.get(User, ids['alice'])
        notify_emergency_change(db, alice, ids['family'], True)
    with TestingSession() as db:
        rows = list(db.scalars(select(NotificationHistory).where(
            NotificationHistory.user_id == ids['bob'],
            NotificationHistory.event_type == 'emergency_busy_changed',
        ).order_by(NotificationHistory.id)).all())
        assert [row.entity_id for row in rows] == [f"{ids['alice']}:1", f"{ids['alice']}:1"]
        assert rows[0].delivered is False and rows[-1].delivered is True
