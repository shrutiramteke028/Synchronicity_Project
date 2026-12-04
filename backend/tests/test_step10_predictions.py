from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import AvailabilityHistory, AvailabilityStatus, Family, FamilyMember, User, UserRole
from app.services.availability_prediction import evaluate_family, predict_user


@pytest.fixture
def prediction_client():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        admin = User(name='Predict Admin', email='predict-admin@example.com', password_hash=hash_password('password123'), current_timezone='UTC')
        member = User(name='Predict Member', email='predict-member@example.com', password_hash=hash_password('password123'), current_timezone='America/New_York')
        other = User(name='Other Family', email='predict-other@example.com', password_hash=hash_password('password123'))
        db.add_all([admin, member, other])
        db.commit()
        for user in (admin, member, other):
            db.refresh(user)
        family = Family(name='Prediction Family', creator_id=admin.id)
        other_family = Family(name='Other Prediction Family', creator_id=other.id)
        db.add_all([family, other_family])
        db.commit()
        db.refresh(family)
        db.refresh(other_family)
        db.add_all([
            FamilyMember(family_id=family.id, user_id=admin.id, role=UserRole.ADMIN),
            FamilyMember(family_id=family.id, user_id=member.id, role=UserRole.MEMBER),
            FamilyMember(family_id=other_family.id, user_id=other.id, role=UserRole.ADMIN),
        ])
        db.commit()
        ids = {'admin': admin.id, 'member': member.id, 'other': other.id, 'family': family.id}

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    tokens = {key: {'Authorization': f'Bearer {create_access_token(str(value))}'} for key, value in ids.items() if key != 'family'}
    yield client, tokens, ids, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _add_history(db, user_id, family_id, statuses):
    base = datetime(2026, 1, 5, 10, tzinfo=timezone.utc)
    for index, status in enumerate(statuses):
        start = base + timedelta(days=index)
        db.add(AvailabilityHistory(
            user_id=user_id,
            family_id=family_id,
            interval_start=start,
            interval_end=start + timedelta(minutes=30),
            status=status,
            source='manual',
            timezone='UTC',
        ))
    db.commit()


def test_prediction_api_uses_explicit_cold_start(prediction_client):
    client, tokens, _ids, _ = prediction_client
    response = client.get('/predictions/family', headers=tokens['admin'])
    assert response.status_code == 200
    body = response.json()
    assert body['cold_start'] is True
    assert any(item['prediction_source'] == 'cold_start' for item in body['predictions'])
    assert all(item['is_prediction'] or item['is_confirmed'] for item in body['predictions'])


def test_training_evaluation_and_confidence(prediction_client):
    client, tokens, ids, TestingSession = prediction_client
    with TestingSession() as db:
        _add_history(db, ids['admin'], ids['family'], ['AVAILABLE', 'AVAILABLE', 'BUSY', 'AVAILABLE', 'BUSY', 'AVAILABLE', 'AVAILABLE', 'BUSY', 'AVAILABLE', 'BUSY'])
        evaluation = evaluate_family(db, ids['family'], ids['admin'])
        assert evaluation.trained is True
        assert evaluation.accuracy is not None
        assert evaluation.f1_score is not None
        user = db.get(User, ids['admin'])
        prediction = predict_user(db, user, datetime(2026, 2, 2, 10, tzinfo=timezone.utc), datetime(2026, 2, 2, 10, 30, tzinfo=timezone.utc))
        assert prediction.prediction_source == 'historical_pattern_model'
        assert 0 < prediction.confidence <= 1
    response = client.get('/predictions/evaluation', headers=tokens['admin'])
    assert response.status_code == 200
    assert response.json()['trained'] is True


def test_authoritative_sleep_and_emergency_override_prediction(prediction_client):
    _client, _tokens, ids, TestingSession = prediction_client
    with TestingSession() as db:
        user = db.get(User, ids['admin'])
        user.sleep_start_minutes = 22 * 60
        user.sleep_end_minutes = 7 * 60
        sleep_prediction = predict_user(db, user, datetime(2026, 1, 5, 23, tzinfo=timezone.utc), datetime(2026, 1, 5, 23, 30, tzinfo=timezone.utc))
        assert sleep_prediction.predicted_status == 'SLEEPING'
        assert sleep_prediction.is_confirmed is True
        user.emergency_busy = True
        emergency_prediction = predict_user(db, user, datetime(2026, 1, 5, 12, tzinfo=timezone.utc), datetime(2026, 1, 5, 12, 30, tzinfo=timezone.utc))
        assert emergency_prediction.predicted_status == 'UNAVAILABLE'
        assert emergency_prediction.prediction_source == 'emergency_override'


def test_prediction_family_authorization_and_isolation(prediction_client):
    client, tokens, ids, _ = prediction_client
    assert client.get(f'/predictions/members/{ids["other"]}', headers=tokens['admin']).status_code == 404
    other_response = client.get('/predictions/family', headers=tokens['other'])
    assert other_response.status_code == 200
    assert len(other_response.json()['predictions']) == 1
    assert other_response.json()['predictions'][0]['user_id'] == ids['other']
    assert client.get('/predictions/family').status_code == 401


def test_history_records_only_real_manual_availability_transitions(prediction_client):
    client, tokens, ids, TestingSession = prediction_client
    assert client.patch('/availability/me', headers=tokens['admin'], json={'current_timezone': 'America/Los_Angeles'}).status_code == 200
    assert client.patch('/availability/me', headers=tokens['admin'], json={'sleep_start_minutes': 1380, 'sleep_end_minutes': 420}).status_code == 200
    assert client.patch('/availability/me', headers=tokens['admin'], json={'availability': 'BUSY'}).status_code == 200
    assert client.patch('/availability/me', headers=tokens['admin'], json={'availability': 'BUSY'}).status_code == 200
    assert client.patch('/availability/me', headers=tokens['admin'], json={'availability': 'AVAILABLE'}).status_code == 200
    with TestingSession() as db:
        rows = list(db.scalars(select(AvailabilityHistory).where(AvailabilityHistory.user_id == ids['admin']).order_by(AvailabilityHistory.id)).all())
        assert [row.status for row in rows] == ['BUSY', 'AVAILABLE']
        assert all(row.source == 'manual' for row in rows)
        assert all(row.interval_end > row.interval_start for row in rows)
        assert all(row.timezone == 'America/Los_Angeles' for row in rows)
        assert isinstance(rows[0].sleep_conflict, bool)


def test_history_records_emergency_transitions_once_with_correct_status(prediction_client):
    client, tokens, ids, TestingSession = prediction_client
    assert client.patch('/calendar/emergency', headers=tokens['admin'], json={'emergency_busy': True}).json() == {'emergency_busy': True}
    assert client.patch('/calendar/emergency', headers=tokens['admin'], json={'emergency_busy': True}).json() == {'emergency_busy': True}
    assert client.patch('/calendar/emergency', headers=tokens['admin'], json={'emergency_busy': False}).json() == {'emergency_busy': False}
    assert client.patch('/calendar/emergency', headers=tokens['admin'], json={'emergency_busy': False}).json() == {'emergency_busy': False}
    with TestingSession() as db:
        rows = list(db.scalars(select(AvailabilityHistory).where(AvailabilityHistory.user_id == ids['admin']).order_by(AvailabilityHistory.id)).all())
        assert [row.status for row in rows] == ['UNAVAILABLE', 'AVAILABLE']
        assert all(row.source == 'emergency' for row in rows)
        assert rows[0].emergency_busy is True
        assert rows[1].emergency_busy is False


def test_history_is_family_scoped_and_cold_start_remains_real_data_only(prediction_client):
    client, tokens, ids, TestingSession = prediction_client
    assert client.patch('/availability/me', headers=tokens['admin'], json={'availability': 'BUSY'}).status_code == 200
    with TestingSession() as db:
        own = list(db.scalars(select(AvailabilityHistory).where(AvailabilityHistory.family_id == ids['family'])).all())
        other = list(db.scalars(select(AvailabilityHistory).where(AvailabilityHistory.user_id == ids['other'])).all())
        assert len(own) == 1
        assert other == []
    response = client.get('/predictions/family', headers=tokens['admin'])
    assert response.status_code == 200
