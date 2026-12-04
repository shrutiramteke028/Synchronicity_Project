from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import Family, FamilyMember, GoogleCalendarConnection, User, UserRole
from app.routers import calendar as calendar_router
from app.services import google_calendar_service


@pytest.fixture
def calendar_client():
    engine = create_engine(
        'sqlite://',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        user = User(
            name='Calendar User',
            email='step7-calendar@example.com',
            password_hash=hash_password('password123'),
        )
        other = User(
            name='Other User',
            email='step7-other@example.com',
            password_hash=hash_password('password123'),
        )
        db.add_all([user, other])
        db.commit()
        db.refresh(user)
        db.refresh(other)
        family = Family(name='Calendar Family', creator_id=user.id)
        db.add(family)
        db.commit()
        db.refresh(family)
        db.add_all([
            FamilyMember(family_id=family.id, user_id=user.id, role=UserRole.ADMIN),
            FamilyMember(family_id=family.id, user_id=other.id, role=UserRole.MEMBER),
        ])
        db.commit()
        tokens = {
            'user': {'Authorization': f'Bearer {create_access_token(str(user.id))}'},
            'other': {'Authorization': f'Bearer {create_access_token(str(other.id))}'},
        }
        ids = {'user': user.id, 'other': other.id}

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client, tokens, ids, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_calendar_status_is_disconnected_by_default(calendar_client):
    client, tokens, _, _ = calendar_client
    response = client.get('/calendar/status', headers=tokens['user'])
    assert response.status_code == 200
    assert response.json() == {'connected': False, 'account_identifier': None}


def test_calendar_connect_returns_backend_oauth_url(calendar_client, monkeypatch):
    client, tokens, _, _ = calendar_client
    monkeypatch.setattr(
        calendar_router,
        'authorization_url',
        lambda user: 'https://accounts.google.com/o/oauth2/v2/auth?state=signed',
    )
    response = client.post('/calendar/connect', headers=tokens['user'])
    assert response.status_code == 200
    assert response.json()['authorization_url'].startswith('https://accounts.google.com/')


def test_oauth_callback_persists_connection_without_exposing_refresh_token(calendar_client, monkeypatch):
    client, _, ids, TestingSession = calendar_client
    monkeypatch.setattr(calendar_router, 'decode_oauth_state', lambda state: ids['user'])
    monkeypatch.setattr(calendar_router, 'exchange_code', lambda code: {'refresh_token': 'sensitive-token'})
    monkeypatch.setattr(
        google_calendar_service,
        '_settings',
        lambda: SimpleNamespace(google_token_encryption_key='0' * 43 + '='),
    )
    response = client.get('/calendar/callback?code=real-code&state=signed-state')
    assert response.status_code == 200
    assert 'connected' in response.text.lower()
    with TestingSession() as db:
        connection = db.scalar(
            select(GoogleCalendarConnection).where(
                GoogleCalendarConnection.user_id == ids['user'],
            )
        )
        assert connection is not None
        assert connection.encrypted_refresh_token != 'sensitive-token'


def test_existing_connection_is_updated_by_user_id_without_duplicates(calendar_client, monkeypatch):
    _, _, ids, TestingSession = calendar_client
    monkeypatch.setattr(
        google_calendar_service,
        '_settings',
        lambda: SimpleNamespace(google_token_encryption_key='0' * 43 + '='),
    )
    with TestingSession() as db:
        first = google_calendar_service.persist_connection(
            db, ids['user'], 'first-token', account_identifier='first@example.com'
        )
        second = google_calendar_service.persist_connection(
            db, ids['user'], 'second-token', account_identifier='second@example.com'
        )
        assert second.id == first.id
        assert db.query(GoogleCalendarConnection).count() == 1
        assert google_calendar_service.decrypt_refresh_token(second) == 'second-token'


def test_status_uses_user_id_and_returns_account_identifier(calendar_client, monkeypatch):
    client, tokens, ids, TestingSession = calendar_client
    monkeypatch.setattr(
        google_calendar_service,
        '_settings',
        lambda: SimpleNamespace(google_token_encryption_key='0' * 43 + '='),
    )
    with TestingSession() as db:
        google_calendar_service.persist_connection(
            db, ids['user'], 'refresh-token', account_identifier='calendar-user@example.com'
        )
    response = client.get('/calendar/status', headers=tokens['user'])
    assert response.status_code == 200
    assert response.json() == {
        'connected': True,
        'account_identifier': 'calendar-user@example.com',
    }


def test_oauth_decline_is_handled_without_connection(calendar_client):
    client, _, ids, TestingSession = calendar_client
    response = client.get('/calendar/callback?error=access_denied&state=signed-state')
    assert response.status_code == 400
    with TestingSession() as db:
        assert db.get(GoogleCalendarConnection, ids['user']) is None


def test_disconnected_free_busy_is_unknown_not_free(calendar_client):
    client, tokens, _, _ = calendar_client
    response = client.get('/calendar/free-busy', headers=tokens['user'])
    assert response.status_code == 200
    body = response.json()
    assert body['connected'] is False
    assert body['busy_intervals'] == []
    assert 'not connected' in body['unavailable_reason'].lower()


def test_family_common_availability_never_treats_unknown_calendar_as_free(calendar_client):
    client, tokens, _, _ = calendar_client
    response = client.get('/calendar/family-common-availability', headers=tokens['user'])
    assert response.status_code == 200
    body = response.json()
    assert body['complete'] is False
    assert body['common_free_intervals'] == []
    assert 'no usable calendar connection' in body['unavailable_reason'].lower()


def test_family_common_availability_excludes_google_busy_interval(calendar_client, monkeypatch):
    client, tokens, ids, TestingSession = calendar_client
    monkeypatch.setattr(calendar_router, 'connection_is_usable', lambda connection: True)
    with TestingSession() as db:
        db.add_all([
            GoogleCalendarConnection(user_id=ids['user'], encrypted_refresh_token='encrypted'),
            GoogleCalendarConnection(user_id=ids['other'], encrypted_refresh_token='encrypted'),
        ])
        db.commit()
    monkeypatch.setattr(
        calendar_router,
        'fetch_free_busy',
        lambda connection, start, end: [{
            'start': datetime(2026, 10, 5, 9, tzinfo=timezone.utc),
            'end': datetime(2026, 10, 5, 10, tzinfo=timezone.utc),
        }],
    )
    response = client.get(
        '/calendar/family-common-availability'
        '?time_min=2026-10-05T08:00:00Z&time_max=2026-10-05T12:00:00Z',
        headers=tokens['user'],
    )
    assert response.status_code == 200
    body = response.json()
    assert body['complete'] is True
    assert body['common_free_intervals'] == [
        {'start': '2026-10-05T08:00:00Z', 'end': '2026-10-05T09:00:00Z'},
        {'start': '2026-10-05T10:00:00Z', 'end': '2026-10-05T12:00:00Z'},
    ]


def test_connected_free_busy_returns_real_busy_intervals(calendar_client, monkeypatch):
    client, tokens, ids, TestingSession = calendar_client
    monkeypatch.setattr(
        google_calendar_service,
        '_settings',
        lambda: SimpleNamespace(google_token_encryption_key='0' * 43 + '='),
    )
    with TestingSession() as db:
        db.add(
            GoogleCalendarConnection(
                user_id=ids['user'],
                encrypted_refresh_token=google_calendar_service._fernet().encrypt(
                    b'encrypted-token'
                ).decode(),
            )
        )
        db.commit()

    monkeypatch.setattr(
        calendar_router,
        'fetch_free_busy',
        lambda connection, start, end: [
            {
                'start': datetime(2026, 10, 5, 9, tzinfo=timezone.utc),
                'end': datetime(2026, 10, 5, 10, tzinfo=timezone.utc),
            }
        ],
    )
    response = client.get('/calendar/free-busy', headers=tokens['user'])
    assert response.status_code == 200
    assert response.json()['connected'] is True
    assert response.json()['busy_intervals'][0]['start'].startswith('2026-10-05T09:00:00')


def test_disconnect_removes_only_current_users_calendar(calendar_client):
    client, tokens, ids, TestingSession = calendar_client
    with TestingSession() as db:
        db.add(GoogleCalendarConnection(user_id=ids['user'], encrypted_refresh_token='encrypted'))
        db.add(GoogleCalendarConnection(user_id=ids['other'], encrypted_refresh_token='encrypted'))
        db.commit()
    response = client.post('/calendar/disconnect', headers=tokens['user'])
    assert response.status_code == 200
    with TestingSession() as db:
        assert db.get(GoogleCalendarConnection, ids['user']) is None
        assert db.get(GoogleCalendarConnection, ids['other']) is not None


def test_emergency_override_persists_and_is_user_scoped(calendar_client):
    client, tokens, ids, TestingSession = calendar_client
    enabled = client.patch(
        '/calendar/emergency',
        headers=tokens['user'],
        json={'emergency_busy': True},
    )
    assert enabled.status_code == 200
    assert enabled.json() == {'emergency_busy': True}
    other = client.get('/calendar/emergency', headers=tokens['other'])
    assert other.status_code == 200
    assert other.json() == {'emergency_busy': False}
    with TestingSession() as db:
        assert db.get(User, ids['user']).emergency_busy is True


def test_calendar_endpoints_require_authentication(calendar_client):
    client, _, _, _ = calendar_client
    assert client.get('/calendar/status').status_code == 401
    assert client.post('/calendar/connect').status_code == 401
    assert client.get('/calendar/free-busy').status_code == 401
    assert client.patch('/calendar/emergency', json={'emergency_busy': True}).status_code == 401
