from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import (
    AvailabilityStatus,
    Family,
    FamilyMember,
    GoogleCalendarConnection,
    User,
    UserRole,
)
from app.services import harmony_engine


@pytest.fixture
def harmony_client(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        admin = User(name='Admin', email='h-admin@example.com', password_hash=hash_password('password123'), current_timezone='UTC')
        member = User(name='Member', email='h-member@example.com', password_hash=hash_password('password123'), current_timezone='America/New_York')
        other = User(name='Other', email='h-other@example.com', password_hash=hash_password('password123'))
        db.add_all([admin, member, other])
        db.commit()
        for user in (admin, member, other):
            db.refresh(user)
        family = Family(name='Harmony Family', creator_id=admin.id)
        other_family = Family(name='Other Family', creator_id=other.id)
        db.add_all([family, other_family])
        db.commit()
        db.refresh(family)
        db.refresh(other_family)
        db.add_all([
            FamilyMember(family_id=family.id, user_id=admin.id, role=UserRole.ADMIN),
            FamilyMember(family_id=family.id, user_id=member.id, role=UserRole.MEMBER),
            FamilyMember(family_id=other_family.id, user_id=other.id, role=UserRole.ADMIN),
            GoogleCalendarConnection(user_id=admin.id, encrypted_refresh_token='encrypted'),
            GoogleCalendarConnection(user_id=member.id, encrypted_refresh_token='encrypted'),
            GoogleCalendarConnection(user_id=other.id, encrypted_refresh_token='encrypted'),
        ])
        db.commit()
        ids = {'admin': admin.id, 'member': member.id, 'other': other.id}

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(harmony_engine, 'connection_is_usable', lambda connection: True)
    monkeypatch.setattr(harmony_engine, 'fetch_free_busy', lambda connection, start, end: [])
    client = TestClient(app)
    tokens = {
        key: {'Authorization': f'Bearer {create_access_token(str(value))}'}
        for key, value in ids.items()
    }
    yield client, tokens, ids, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _window():
    return (
        datetime(2026, 11, 9, 8, tzinfo=timezone.utc),
        datetime(2026, 11, 9, 14, tzinfo=timezone.utc),
    )


def _query(start, end):
    return f'time_min={start.isoformat().replace("+00:00", "Z")}&time_max={end.isoformat().replace("+00:00", "Z")}'


def test_overlapping_family_window_is_ranked_and_explained(harmony_client):
    client, tokens, _ids, _ = harmony_client
    start, end = _window()
    response = client.get(
        f'/harmony/recommendations?{_query(start, end)}',
        headers=tokens['admin'],
    )
    assert response.status_code == 200
    body = response.json()
    assert body['complete'] is True
    assert body['candidates']
    assert body['candidates'][0]['harmony_score'] == 100.0
    assert body['candidates'][0]['available_members'] == 2
    assert body['candidates'][0]['explanation']


def test_no_overlap_from_google_busy_intervals(harmony_client, monkeypatch):
    client, tokens, _ids, _ = harmony_client
    start, end = _window()
    monkeypatch.setattr(
        harmony_engine,
        'fetch_free_busy',
        lambda connection, low, high: [{'start': start, 'end': end}],
    )
    response = client.get(
        f'/harmony/recommendations?{_query(start, end)}',
        headers=tokens['admin'],
    )
    assert response.status_code == 200
    assert response.json()['candidates'] == []


def test_manual_busy_member_has_no_candidate(harmony_client):
    client, tokens, ids, TestingSession = harmony_client
    with TestingSession() as db:
        db.get(User, ids['member']).availability = AvailabilityStatus.BUSY
        db.commit()
    start, end = _window()
    response = client.get(
        f'/harmony/recommendations?{_query(start, end)}',
        headers=tokens['admin'],
    )
    assert response.status_code == 200
    assert response.json()['candidates'] == []


def test_emergency_busy_member_has_no_candidate(harmony_client):
    client, tokens, ids, TestingSession = harmony_client
    with TestingSession() as db:
        db.get(User, ids['member']).emergency_busy = True
        db.commit()
    start, end = _window()
    response = client.get(
        f'/harmony/recommendations?{_query(start, end)}',
        headers=tokens['admin'],
    )
    assert response.status_code == 200
    assert response.json()['candidates'] == []


def test_sleep_schedule_removes_local_sleep_windows(harmony_client):
    client, tokens, _ids, _ = harmony_client
    start = datetime(2026, 11, 9, 0, tzinfo=timezone.utc)
    end = datetime(2026, 11, 9, 5, tzinfo=timezone.utc)
    response = client.get(
        f'/harmony/recommendations?{_query(start, end)}',
        headers=tokens['admin'],
    )
    assert response.status_code == 200
    assert response.json()['candidates'] == []


def test_missing_calendar_is_incomplete_not_free(harmony_client, monkeypatch):
    client, tokens, ids, TestingSession = harmony_client
    monkeypatch.setattr(harmony_engine, 'connection_is_usable', lambda connection: connection is not None and connection.user_id == ids['admin'])
    start, end = _window()
    response = client.get(
        f'/harmony/recommendations?{_query(start, end)}',
        headers=tokens['admin'],
    )
    assert response.status_code == 200
    body = response.json()
    assert body['complete'] is False
    assert body['candidates'] == []
    assert 'Member' in body['unavailable_reason']


def test_harmony_score_normalization_and_policy(harmony_client):
    client, tokens, _ids, _ = harmony_client
    start, end = _window()
    body = client.get(
        f'/harmony/recommendations?{_query(start, end)}',
        headers=tokens['admin'],
    ).json()
    assert set(body['policy']) == {'coverage', 'availability_quality', 'sleep_fit', 'timezone_convenience', 'duration'}
    assert all(0 <= item['harmony_score'] <= 100 for item in body['candidates'])


def test_family_isolation(harmony_client):
    client, tokens, _ids, _ = harmony_client
    response = client.get('/harmony/recommendations', headers=tokens['other'])
    assert response.status_code == 200
    assert response.json()['candidates']
    assert response.json()['candidates'][0]['total_members'] == 1


def test_unauthorized_access_is_rejected(harmony_client):
    client, _, _, _ = harmony_client
    assert client.get('/harmony/recommendations').status_code == 401


def test_window_limit_and_invalid_range(harmony_client):
    client, tokens, _ids, _ = harmony_client
    too_long = client.get('/harmony/recommendations?time_min=2026-11-01T00:00:00Z&time_max=2026-11-20T00:00:00Z', headers=tokens['admin'])
    invalid = client.get('/harmony/recommendations?time_min=2026-11-10T00:00:00Z&time_max=2026-11-09T00:00:00Z', headers=tokens['admin'])
    assert too_long.status_code == 422
    assert invalid.status_code == 422


def test_sleep_preferences_save_and_retrieve_per_user(harmony_client):
    client, tokens, _ids, _ = harmony_client
    saved_admin = client.patch(
        '/availability/me',
        headers=tokens['admin'],
        json={'sleep_start_minutes': 23 * 60, 'sleep_end_minutes': 7 * 60},
    )
    saved_member = client.patch(
        '/availability/me',
        headers=tokens['member'],
        json={'sleep_start_minutes': 1 * 60, 'sleep_end_minutes': 8 * 60},
    )
    assert saved_admin.status_code == 200
    assert saved_member.status_code == 200
    assert saved_admin.json()['sleep_start_minutes'] == 1380
    assert saved_admin.json()['sleep_end_minutes'] == 420
    assert client.get('/availability/me', headers=tokens['admin']).json()['sleep_start_minutes'] == 1380
    assert client.get('/availability/me', headers=tokens['member']).json()['sleep_start_minutes'] == 60


def test_sleep_preferences_reject_invalid_or_partial_values(harmony_client):
    client, tokens, _ids, _ = harmony_client
    assert client.patch(
        '/availability/me',
        headers=tokens['admin'],
        json={'sleep_start_minutes': 1440, 'sleep_end_minutes': 420},
    ).status_code == 422
    assert client.patch(
        '/availability/me',
        headers=tokens['admin'],
        json={'sleep_start_minutes': 1380},
    ).status_code == 422
    assert client.patch(
        '/availability/me',
        headers=tokens['admin'],
        json={'sleep_start_minutes': 600, 'sleep_end_minutes': 600},
    ).status_code == 422
    assert client.patch(
        '/availability/me',
        json={'sleep_start_minutes': 1380, 'sleep_end_minutes': 420},
    ).status_code == 401


def test_saved_overnight_sleep_is_applied_in_member_timezone(harmony_client):
    client, tokens, _ids, _ = harmony_client
    assert client.patch(
        '/availability/me',
        headers=tokens['admin'],
        json={'sleep_start_minutes': 23 * 60, 'sleep_end_minutes': 7 * 60},
    ).status_code == 200
    assert client.patch(
        '/availability/me',
        headers=tokens['member'],
        json={'sleep_start_minutes': 23 * 60, 'sleep_end_minutes': 7 * 60},
    ).status_code == 200
    early = client.get(
        '/harmony/recommendations?time_min=2026-11-09T04:00:00Z&time_max=2026-11-09T06:00:00Z',
        headers=tokens['admin'],
    ).json()
    daytime = client.get(
        '/harmony/recommendations?time_min=2026-11-09T15:00:00Z&time_max=2026-11-09T17:00:00Z',
        headers=tokens['admin'],
    ).json()
    assert early['candidates'] == []
    assert daytime['candidates']
