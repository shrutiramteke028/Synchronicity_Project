from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import Family, FamilyCall, FamilyCallParticipant, FamilyMember, NotificationHistory, User, UserRole
from app.services.livekit_service import LiveKitApiError


@pytest.fixture
def call_client(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        alice = User(name='Alice', email='alice-calls@example.com', password_hash=hash_password('password123'))
        bob = User(name='Bob', email='bob-calls@example.com', password_hash=hash_password('password123'))
        eve = User(name='Eve', email='eve-calls@example.com', password_hash=hash_password('password123'))
        db.add_all([alice, bob, eve])
        db.commit()
        for user in (alice, bob, eve):
            db.refresh(user)
        family = Family(name='Call Family', creator_id=alice.id)
        other = Family(name='Other Family', creator_id=eve.id)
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
    monkeypatch.setattr('app.routers.calls.create_access_token', lambda *args, **kwargs: 'livekit-token-test')
    monkeypatch.setattr('app.routers.calls.livekit_url', lambda: 'wss://example.livekit.cloud')
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    tokens = {key: {'Authorization': f'Bearer {create_access_token(str(value))}'} for key, value in ids.items() if key != 'family'}
    yield client, tokens, ids, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_start_join_leave_and_family_isolation(call_client):
    client, tokens, ids, TestingSession = call_client
    started = client.post('/calls/start', headers=tokens['alice'])
    assert started.status_code == 201, started.text
    body = started.json()
    call_id = body['call']['id']
    assert body['livekit_token'] == 'livekit-token-test'
    assert body['call']['family_id'] == ids['family']

    with TestingSession() as db:
        events = list(db.scalars(select(NotificationHistory).where(NotificationHistory.family_id == ids['family'])).all())
        assert [event.event_type for event in events] == ['family_call_invitation']

    joined = client.post(f'/calls/{call_id}/join', headers=tokens['bob'])
    assert joined.status_code == 200
    assert {item['user_id'] for item in joined.json()['call']['participants']} == {ids['alice'], ids['bob']}
    assert client.post(f'/calls/{call_id}/join', headers=tokens['eve']).status_code == 404
    assert client.get(f'/calls/{call_id}', headers=tokens['eve']).status_code == 404

    alice_left = client.post(f'/calls/{call_id}/leave', headers=tokens['alice'])
    assert alice_left.status_code == 200
    assert alice_left.json()['status'] == 'ACTIVE'
    duplicate_alice_leave = client.post(f'/calls/{call_id}/leave', headers=tokens['alice'])
    assert duplicate_alice_leave.status_code == 200
    assert duplicate_alice_leave.json()['status'] == 'ACTIVE'
    bob_left = client.post(f'/calls/{call_id}/leave', headers=tokens['bob'])
    assert bob_left.status_code == 200
    assert bob_left.json()['status'] == 'ENDED'
    with TestingSession() as db:
        call = db.get(FamilyCall, call_id)
        participants = list(db.scalars(select(FamilyCallParticipant).where(FamilyCallParticipant.call_id == call_id)).all())
        assert call.status == 'ENDED'
        assert len(participants) == 2 and all(item.left_at is not None for item in participants)

    restarted = client.post('/calls/start', headers=tokens['alice'])
    assert restarted.status_code == 201
    assert restarted.json()['call']['status'] == 'ACTIVE'
    assert restarted.json()['call']['id'] != call_id


def test_active_call_reuses_room_and_livekit_failure_is_safe(call_client, monkeypatch):
    client, tokens, _ids, _TestingSession = call_client
    first = client.post('/calls/start', headers=tokens['alice'])
    assert first.status_code == 201
    second = client.post('/calls/start', headers=tokens['alice'])
    assert second.status_code == 201
    assert second.json()['call']['id'] == first.json()['call']['id']

    monkeypatch.setattr('app.routers.calls.create_access_token', lambda *args, **kwargs: (_ for _ in ()).throw(LiveKitApiError('LiveKit unavailable')))
    failed_join = client.post(f"/calls/{first.json()['call']['id']}/join", headers=tokens['bob'])
    assert failed_join.status_code == 503
    assert 'LiveKit unavailable' in failed_join.json()['detail']

from datetime import timedelta


def test_decline_cancel_and_missed_call_transitions(call_client):
    client, tokens, ids, TestingSession = call_client
    started = client.post('/calls/start', headers=tokens['alice'])
    call_id = started.json()['call']['id']

    assert client.post(f'/calls/{call_id}/decline', headers=tokens['eve']).status_code == 404
    assert client.post(f'/calls/{call_id}/cancel', headers=tokens['bob']).status_code == 403
    declined = client.post(f'/calls/{call_id}/decline', headers=tokens['bob'])
    assert declined.status_code == 200
    assert declined.json()['status'] == 'declined'
    with TestingSession() as db:
        assert db.scalar(select(FamilyCallParticipant).where(
            FamilyCallParticipant.call_id == call_id,
            FamilyCallParticipant.user_id == ids['bob'],
        )) is None

    next_call = client.post('/calls/start', headers=tokens['alice'])
    next_id = next_call.json()['call']['id']
    assert client.post(f'/calls/{next_id}/missed', headers=tokens['bob']).status_code == 409
    with TestingSession() as db:
        call = db.get(FamilyCall, next_id)
        call.started_at = datetime.now(timezone.utc) - timedelta(minutes=2)
        db.commit()
    missed = client.post(f'/calls/{next_id}/missed', headers=tokens['bob'])
    assert missed.status_code == 200
    assert missed.json()['status'] == 'missed'

    cancelled = client.post('/calls/start', headers=tokens['alice'])
    cancel_id = cancelled.json()['call']['id']
    assert client.post(f'/calls/{cancel_id}/cancel', headers=tokens['alice']).json()['status'] == 'cancelled'
    assert client.post(f'/calls/{cancel_id}/join', headers=tokens['bob']).status_code == 409
