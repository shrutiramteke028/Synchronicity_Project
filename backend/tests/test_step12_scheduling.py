from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import (
    AvailabilityStatus,
    Family,
    FamilyMember,
    HarmonyRecommendation,
    NotificationHistory,
    ProposalResponse,
    SchedulingProposal,
    User,
    UserRole,
)
from app.schemas.harmony import HarmonyCandidate, HarmonyRecommendationsResponse


@pytest.fixture
def step12_client(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        alice = User(name='Alice', email='alice-step12@example.com', password_hash=hash_password('password123'))
        bob = User(name='Bob', email='bob-step12@example.com', password_hash=hash_password('password123'))
        eve = User(name='Eve', email='eve-step12@example.com', password_hash=hash_password('password123'))
        db.add_all([alice, bob, eve])
        db.commit()
        for user in (alice, bob, eve):
            db.refresh(user)
        family = Family(name='Family A', creator_id=alice.id)
        other = Family(name='Family B', creator_id=eve.id)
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


def _recommendation(db, family_id: int, created_by: int, offset: int = 1) -> HarmonyRecommendation:
    start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=offset)
    row = HarmonyRecommendation(
        family_id=family_id,
        created_by=created_by,
        start_at=start,
        end_at=start + timedelta(minutes=30),
        harmony_score=92.0,
        available_members=2,
        total_members=2,
        timezones_json='["UTC"]',
        conflicts_json='[]',
        explanation_json='["Common availability"]',
        prediction_summary_json='[]',
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _proposal(client, token, recommendation_id: int):
    response = client.post(
        f'/harmony/runs/{recommendation_id}/proposals',
        headers=token,
        json={'recommendation_id': recommendation_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_notification_history_read_state_is_persisted_and_authorized(step12_client):
    client, tokens, ids, TestingSession = step12_client
    with TestingSession() as db:
        row = NotificationHistory(
            user_id=ids['alice'], family_id=ids['family'], event_type='test_event',
            category='family_membership_updates', title='Test', body='Read me',
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        notification_id = row.id

    history = client.get('/notifications/history?format=object', headers=tokens['alice'])
    assert history.status_code == 200
    assert history.json()['items'][0]['is_read'] is False
    marked = client.post(f'/notifications/history/{notification_id}/read', headers=tokens['alice'])
    assert marked.status_code == 200
    assert marked.json()['is_read'] is True
    assert client.post(f'/notifications/history/{notification_id}/read', headers=tokens['bob']).status_code == 404

    with TestingSession() as db:
        assert db.get(NotificationHistory, notification_id).is_read is True


def test_harmony_run_persists_and_retrieves_family_scoped_recommendation(step12_client, monkeypatch):
    client, tokens, ids, _TestingSession = step12_client
    start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=1)
    result = HarmonyRecommendationsResponse(
        complete=True,
        time_min=start,
        time_max=start + timedelta(days=1),
        candidates=[HarmonyCandidate(
            start=start,
            end=start + timedelta(minutes=30),
            timezones=['UTC'],
            harmony_score=90,
            available_members=2,
            total_members=2,
            conflicts=[],
            explanation=['Common availability'],
        )],
        policy={'minimum_slot_minutes': 20},
    )
    monkeypatch.setattr('app.routers.harmony.get_recommendations', lambda *args, **kwargs: result)
    created = client.post('/harmony/runs', headers=tokens['alice'])
    assert created.status_code == 200, created.text
    run_id = created.json()['run_id']
    assert created.json()['recommendations'][0]['family_id'] == ids['family']
    retrieved = client.get(f'/harmony/runs/{run_id}', headers=tokens['bob'])
    assert retrieved.status_code == 200
    assert retrieved.json()['recommendations'][0]['id'] == run_id
    assert client.get(f'/harmony/runs/{run_id}', headers=tokens['eve']).status_code == 404


def test_proposal_responses_are_family_scoped_and_notify_members(step12_client):
    client, tokens, ids, TestingSession = step12_client
    with TestingSession() as db:
        recommendation = _recommendation(db, ids['family'], ids['alice'])
        recommendation_id = recommendation.id
    created = _proposal(client, tokens['alice'], recommendation_id)
    proposal_id = created['id']
    assert client.post(f'/harmony/proposals/{proposal_id}/respond', headers=tokens['eve'], json={'response': 'ACCEPT'}).status_code == 403
    bob_response = client.post(f'/harmony/proposals/{proposal_id}/respond', headers=tokens['bob'], json={'response': 'ACCEPT', 'reason': 'Works for me', 'preferred_time': '2030-01-01T18:30:00Z'})
    assert bob_response.status_code == 200
    alice_response = client.post(f'/harmony/proposals/{proposal_id}/respond', headers=tokens['alice'], json={'response': 'ACCEPT'})
    assert alice_response.status_code == 200
    assert alice_response.json()['status'] == 'READY'
    confirmed = client.post(f'/harmony/proposals/{proposal_id}/confirm', headers=tokens['alice'])
    assert confirmed.status_code == 200
    assert confirmed.json()['status'] == 'CONFIRMED'
    with TestingSession() as db:
        responses = list(db.scalars(select(ProposalResponse).where(ProposalResponse.proposal_id == proposal_id)).all())
        events = list(db.scalars(select(NotificationHistory).where(NotificationHistory.family_id == ids['family'])).all())
        assert {item.user_id for item in responses} == {ids['alice'], ids['bob']}
        assert next(item for item in responses if item.user_id == ids['bob']).preferred_time is not None
        assert {item.event_type for item in events} >= {
            'scheduling_proposal_created', 'scheduling_proposal_response', 'scheduling_proposal_confirmed'
        }


def test_confirmation_rejects_manual_busy_and_marks_proposal_invalid(step12_client):
    client, tokens, ids, TestingSession = step12_client
    with TestingSession() as db:
        recommendation = _recommendation(db, ids['family'], ids['alice'], offset=2)
        recommendation_id = recommendation.id
    proposal_id = _proposal(client, tokens['alice'], recommendation_id)['id']
    assert client.post(f'/harmony/proposals/{proposal_id}/respond', headers=tokens['alice'], json={'response': 'ACCEPT'}).status_code == 200
    assert client.post(f'/harmony/proposals/{proposal_id}/respond', headers=tokens['bob'], json={'response': 'ACCEPT'}).status_code == 200
    with TestingSession() as db:
        db.get(User, ids['bob']).availability = AvailabilityStatus.BUSY
        db.commit()
    confirmation = client.post(f'/harmony/proposals/{proposal_id}/confirm', headers=tokens['alice'])
    assert confirmation.status_code == 200
    assert confirmation.json()['status'] == 'INVALID'
    assert 'unavailable' in confirmation.json()['invalid_reason'].lower()
    with TestingSession() as db:
        assert db.get(SchedulingProposal, proposal_id).status == 'INVALID'


def _make_ready_proposal(client, tokens, ids, TestingSession, offset: int):
    with TestingSession() as db:
        recommendation = _recommendation(db, ids['family'], ids['alice'], offset=offset)
        recommendation_id = recommendation.id
    proposal_id = _proposal(client, tokens['alice'], recommendation_id)['id']
    assert client.post(f'/harmony/proposals/{proposal_id}/respond', headers=tokens['alice'], json={'response': 'ACCEPT'}).status_code == 200
    assert client.post(f'/harmony/proposals/{proposal_id}/respond', headers=tokens['bob'], json={'response': 'ACCEPT'}).status_code == 200
    return proposal_id, recommendation_id


def test_confirmation_rejects_sleep_schedule_conflict(step12_client):
    client, tokens, ids, TestingSession = step12_client
    proposal_id, recommendation_id = _make_ready_proposal(client, tokens, ids, TestingSession, offset=3)
    with TestingSession() as db:
        recommendation = db.get(HarmonyRecommendation, recommendation_id)
        bob = db.get(User, ids['bob'])
        bob.sleep_start_minutes = 0
        bob.sleep_end_minutes = 1440
        db.commit()
        assert recommendation is not None
    confirmation = client.post(f'/harmony/proposals/{proposal_id}/confirm', headers=tokens['alice'])
    assert confirmation.status_code == 200
    assert confirmation.json()['status'] == 'INVALID'
    assert 'sleep schedule' in confirmation.json()['invalid_reason'].lower()


def test_confirmation_rejects_read_only_google_calendar_conflict(step12_client, monkeypatch):
    client, tokens, ids, TestingSession = step12_client
    proposal_id, recommendation_id = _make_ready_proposal(client, tokens, ids, TestingSession, offset=4)
    with TestingSession() as db:
        recommendation = db.get(HarmonyRecommendation, recommendation_id)
        bob = db.get(User, ids['bob'])
        from app.models import GoogleCalendarConnection
        bob.google_calendar_connection = GoogleCalendarConnection(
            user_id=bob.id,
            encrypted_refresh_token='test-encrypted-token',
        )
        db.commit()
        start = recommendation.start_at
        end = recommendation.end_at
    monkeypatch.setattr('app.routers.harmony.connection_is_usable', lambda connection: True)
    monkeypatch.setattr('app.routers.harmony.fetch_free_busy', lambda connection, time_min, time_max: [{'start': start, 'end': end}])
    confirmation = client.post(f'/harmony/proposals/{proposal_id}/confirm', headers=tokens['alice'])
    assert confirmation.status_code == 200
    assert confirmation.json()['status'] == 'INVALID'
    assert 'google calendar' in confirmation.json()['invalid_reason'].lower()
