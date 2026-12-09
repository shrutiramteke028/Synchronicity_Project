from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import ChildIncident, ChildProfile, ChildRoutine, ChildRoutineOccurrence, ChildRoutineScheduleOverride, ChildWeeklyReport, DeviceToken, Family, FamilyMember, FestivalEventDelivery, NotificationHistory, NotificationPreference, User, UserRole


@pytest.fixture
def children_client(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        admin = User(name='Mira', email='mira-child@example.com', password_hash=hash_password('password123'))
        caregiver = User(name='Dev', email='dev-child@example.com', password_hash=hash_password('password123'))
        outsider = User(name='Noor', email='noor-child@example.com', password_hash=hash_password('password123'))
        db.add_all([admin, caregiver, outsider]); db.commit()
        for user in (admin, caregiver, outsider): db.refresh(user)
        family = Family(name='Routine Home', creator_id=admin.id)
        other = Family(name='Other Home', creator_id=outsider.id)
        db.add_all([family, other]); db.commit(); db.refresh(family); db.refresh(other)
        db.add_all([FamilyMember(family_id=family.id, user_id=admin.id, role=UserRole.ADMIN),
                    FamilyMember(family_id=family.id, user_id=caregiver.id, role=UserRole.MEMBER),
                    FamilyMember(family_id=other.id, user_id=outsider.id, role=UserRole.ADMIN)])
        db.commit()
        ids = {'admin': admin.id, 'caregiver': caregiver.id, 'outsider': outsider.id, 'family': family.id}
    def override_get_db():
        with TestingSession() as db: yield db
    monkeypatch.setattr('app.services.notification_service._send_token', lambda *args, **kwargs: True)
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    tokens = {key: {'Authorization': f'Bearer {create_access_token(str(value))}'} for key, value in ids.items() if key != 'family'}
    yield client, tokens, ids, TestingSession
    app.dependency_overrides.clear(); Base.metadata.drop_all(engine); engine.dispose()


def test_children_routines_status_progress_override_and_incident_family_isolation(children_client, monkeypatch):
    client, tokens, ids, TestingSession = children_client
    assert client.get('/children').status_code == 401
    child_response = client.post('/children', headers=tokens['admin'], json={'name': 'Aarav'})
    assert child_response.status_code == 201, child_response.text
    child_id = child_response.json()['id']
    second = client.post('/children', headers=tokens['admin'], json={'name': 'Tara'})
    assert second.status_code == 201 and second.json()['id'] != child_id
    member_child = client.post('/children', headers=tokens['caregiver'], json={'name': 'Member-created'})
    assert member_child.status_code == 201, member_child.text
    assert client.patch(f"/children/{member_child.json()['id']}", headers=tokens['caregiver'], json={'name': 'Member-edited'}).status_code == 200
    assert client.get('/children', headers=tokens['outsider']).json()['children'] == []
    assert client.get(f'/children/{child_id}', headers=tokens['outsider']).status_code == 404

    monday = date(2026, 1, 5)
    routine = client.post(f'/children/{child_id}/routines', headers=tokens['admin'], json={
        'activity_name': 'Study', 'category': 'STUDY', 'start_minute': 17*60, 'end_minute': 20*60,
        'weekdays': [0, 1, 2, 3, 4, 5], 'description': 'Homework'})
    assert routine.status_code == 201, routine.text
    routine_id = routine.json()['id']
    reading = client.post(f"/children/{second.json()['id']}/routines", headers=tokens['admin'], json={
        'activity_name': 'Reading', 'category': 'READING', 'start_minute': 20*60,
        'duration_minutes': 30, 'weekdays': [2]})
    assert reading.status_code == 201 and reading.json()['end_minute'] == 20*60 + 30
    member_routine = client.post(f"/children/{second.json()['id']}/routines", headers=tokens['caregiver'], json={
        'activity_name': 'Member routine', 'start_minute': 600, 'duration_minutes': 30, 'weekdays': [4]})
    assert member_routine.status_code == 201, member_routine.text
    assert client.patch(f"/children/{second.json()['id']}/routines/{member_routine.json()['id']}", headers=tokens['caregiver'], json={'activity_name': 'Updated member routine'}).status_code == 200

    daily = client.get(f'/children/{child_id}/daily', params={'activity_date': monday.isoformat()}, headers=tokens['caregiver'])
    occurrences = daily.json()['occurrences']
    assert len(occurrences) == 1 and occurrences[0]['status'] == 'NOT_REPORTED'
    occurrence_id = occurrences[0]['id']
    tara_schedule = client.get(f"/children/{second.json()['id']}/daily", params={'activity_date': (monday + timedelta(days=2)).isoformat()}, headers=tokens['caregiver'])
    assert [row['activity_name'] for row in tara_schedule.json()['occurrences']] == ['Reading']
    assert client.get(f'/children/{child_id}/daily', params={'activity_date': (monday + timedelta(days=6)).isoformat()}, headers=tokens['caregiver']).json()['occurrences'] == []
    # Repeated access does not create duplicate activity entries.
    assert len(client.get(f'/children/{child_id}/daily', params={'activity_date': monday.isoformat()}, headers=tokens['caregiver']).json()['occurrences']) == 1

    updated = client.put(f'/children/{child_id}/daily/{monday.isoformat()}/statuses', headers=tokens['caregiver'], json={'updates': [{'occurrence_id': occurrence_id, 'status': 'PARTIALLY_COMPLETED'}]})
    assert updated.status_code == 200 and updated.json()['occurrences'][0]['status'] == 'PARTIALLY_COMPLETED'
    assert client.put(f'/children/{child_id}/daily/{monday.isoformat()}/statuses', headers=tokens['caregiver'], json={'updates': [{'occurrence_id': occurrence_id, 'status': 'NOT_REPORTED'}]}).status_code == 422
    override = client.patch(f'/children/{child_id}/daily/{occurrence_id}/schedule', params={'activity_date': monday.isoformat()}, headers=tokens['caregiver'], json={'end_minute': 18*60})
    assert override.status_code == 200 and override.json()['schedule_overridden'] is True
    with TestingSession() as db:
        saved_routine = db.get(__import__('app.models', fromlist=['ChildRoutine']).ChildRoutine, routine_id)
        assert saved_routine.end_minute == 20*60
        saved = db.get(ChildRoutineOccurrence, occurrence_id)
        assert saved.end_minute == 20*60 and saved.status == 'PARTIALLY_COMPLETED'
        stored_override = db.scalar(select(ChildRoutineScheduleOverride).where(ChildRoutineScheduleOverride.occurrence_id == occurrence_id))
        assert stored_override is not None and stored_override.end_minute == 18*60

    # Create two additional Monday occurrences to exercise every selectable status.
    for name, category, begin, finish, selection in [
        ('Reading', 'READING', 20*60, 20*60+30, 'COMPLETED'),
        ('Outdoor Play', 'EXERCISE', 16*60, 17*60, 'NOT_COMPLETED'),
    ]:
        created = client.post(f'/children/{child_id}/routines', headers=tokens['admin'], json={
            'activity_name': name, 'category': category, 'start_minute': begin, 'end_minute': finish, 'weekdays': [0]})
        assert created.status_code == 201
    daily = client.get(f'/children/{child_id}/daily', params={'activity_date': monday.isoformat()}, headers=tokens['caregiver']).json()['occurrences']
    by_name = {row['activity_name']: row for row in daily}
    # Keep the earlier temporary edit and partial status on Study, then submit the other two statuses.
    update = client.put(f'/children/{child_id}/daily/{monday.isoformat()}/statuses', headers=tokens['caregiver'], json={'updates': [
        {'occurrence_id': by_name['Reading']['id'], 'status': 'COMPLETED'},
        {'occurrence_id': by_name['Outdoor Play']['id'], 'status': 'NOT_COMPLETED'},
    ]})
    assert update.status_code == 200
    reloaded = client.get(f'/children/{child_id}/daily', params={'activity_date': monday.isoformat()}, headers=tokens['caregiver'])
    assert reloaded.status_code == 200
    reloaded_by_name = {row['activity_name']: row for row in reloaded.json()['occurrences']}
    assert reloaded_by_name['Study']['status'] == 'PARTIALLY_COMPLETED'
    assert reloaded_by_name['Reading']['status'] == 'COMPLETED'
    assert reloaded_by_name['Outdoor Play']['status'] == 'NOT_COMPLETED'
    with TestingSession() as db:
        assert {db.get(ChildRoutineOccurrence, row['id']).status for row in reloaded_by_name.values()} == {
            'PARTIALLY_COMPLETED', 'COMPLETED', 'NOT_COMPLETED',
        }
    # Generate the remainder of the planned week; five occurrences remain NOT_REPORTED.
    for offset in range(1, 6):
        client.get(f'/children/{child_id}/daily', params={'activity_date': (monday + timedelta(days=offset)).isoformat()}, headers=tokens['caregiver'])
    progress = client.get(f'/children/{child_id}/weekly-progress', params={'week_start': monday.isoformat()}, headers=tokens['caregiver'])
    assert progress.status_code == 200, progress.text
    summary = progress.json()
    assert summary['total_scheduled'] == 8 and summary['completed'] == 1
    assert summary['partially_completed'] == 1 and summary['not_completed'] == 1 and summary['not_reported'] == 5
    assert summary['reporting_coverage_percent'] == 37.5
    assert summary['completion_percent'] == 33.3

    assert client.post('/notifications/register-device', headers=tokens['admin'], json={
        'device_token': 'admin-device-token-1234567890', 'device_platform': 'web',
    }).status_code == 200
    assert client.post('/notifications/register-device', headers=tokens['caregiver'], json={
        'device_token': 'reporter-device-token-1234567890', 'device_platform': 'web',
    }).status_code == 200
    sent_tokens = []
    monkeypatch.setattr('app.services.notification_service._send_token', lambda token, *_args, **_kwargs: sent_tokens.append(token) or True)
    report = client.post(f'/children/{child_id}/incidents', headers=tokens['caregiver'], json={'category': 'INJURY', 'description': 'Minor injury; caregiver informed.'})
    assert report.status_code == 201
    assert report.json()['child_name'] == 'Aarav' and report.json()['reporter_name'] == 'Dev'
    assert set(sent_tokens) == {'admin-device-token-1234567890'}
    incident_id = report.json()['id']
    assert client.get('/children/incidents', headers=tokens['outsider']).json()['incidents'] == []
    history = client.get(f'/children/incidents?child_id={child_id}', headers=tokens['caregiver'])
    assert history.status_code == 200 and len(history.json()['incidents']) == 1
    saved_history = history.json()['incidents'][0]
    assert saved_history['id'] == incident_id
    assert saved_history['child_id'] == child_id and saved_history['child_name'] == 'Aarav'
    assert saved_history['category'] == 'INJURY'
    assert saved_history['description'] == 'Minor injury; caregiver informed.'
    assert saved_history['reporter_name'] == 'Dev'
    assert saved_history['created_at'] == report.json()['created_at']
    assert client.get(f"/children/incidents?child_id={second.json()['id']}", headers=tokens['caregiver']).json()['incidents'] == []
    assert client.get(f'/children/incidents?child_id={child_id}', headers=tokens['outsider']).status_code == 404
    recipient_history = client.get('/notifications/history', headers=tokens['admin'])
    assert recipient_history.status_code == 200
    assert any(row['event_type'] == 'child_incident_reported' and row['delivered'] for row in recipient_history.json())
    with TestingSession() as db:
        incident = db.get(ChildIncident, incident_id)
        assert incident.family_id == ids['family'] and incident.reported_by == ids['caregiver']
        notifications = list(db.scalars(select(NotificationHistory).where(NotificationHistory.event_type == 'child_incident_reported')).all())
        assert len(notifications) == 1 and notifications[0].user_id == ids['admin']
        assert notifications[0].family_id == ids['family'] and notifications[0].entity_id == str(incident_id)
        assert notifications[0].delivered is True
        assert notifications[0].title == 'Aarav: INJURY'
        assert 'Minor injury; caregiver informed.' in notifications[0].body
        assert 'reported by Dev' in notifications[0].body
        assert report.json()['created_at'] in notifications[0].body
    assert client.delete(f'/children/{child_id}', headers=tokens['admin']).status_code == 409


def test_incident_delivery_failure_is_logged_and_retained_in_history(children_client, monkeypatch, caplog):
    client, tokens, ids, TestingSession = children_client
    child = client.post('/children', headers=tokens['admin'], json={'name': 'Failure Check'}).json()
    assert client.post('/notifications/register-device', headers=tokens['admin'], json={
        'device_token': 'admin-device-token-failure-123', 'device_platform': 'web',
    }).status_code == 200
    monkeypatch.setattr('app.services.notification_service._send_token', lambda *_args, **_kwargs: False)
    with caplog.at_level(30, logger='app.services.notification_service'):
        report = client.post(f"/children/{child['id']}/incidents", headers=tokens['caregiver'], json={
            'category': 'ACCIDENT', 'description': 'Delivery failure persistence check.',
        })
    assert report.status_code == 201, report.text
    assert 'Notification not delivered: event_type=child_incident_reported' in caplog.text
    history = client.get('/notifications/history', headers=tokens['admin'])
    failed = [row for row in history.json() if row['event_type'] == 'child_incident_reported']
    assert len(failed) == 1 and failed[0]['delivered'] is False
    with TestingSession() as db:
        incident = db.get(ChildIncident, report.json()['id'])
        notification = db.scalar(select(NotificationHistory).where(
            NotificationHistory.event_type == 'child_incident_reported',
            NotificationHistory.entity_id == str(report.json()['id']),
        ))
        assert incident is not None and incident.family_id == ids['family']
        assert notification is not None and notification.delivered is False


def test_child_api_requires_family_and_admin_and_validates_routines(children_client):
    client, tokens, _ids, _TestingSession = children_client
    assert client.get('/children', headers=tokens['outsider']).status_code == 200
    no_membership = client.get('/children')
    assert no_membership.status_code == 401
    child = client.post('/children', headers=tokens['admin'], json={'name': 'Sam'}).json()
    bad_time = client.post(f"/children/{child['id']}/routines", headers=tokens['admin'], json={'activity_name': 'Reading', 'start_minute': 500, 'end_minute': 499, 'weekdays': [0]})
    assert bad_time.status_code == 422
    bad_day = client.post(f"/children/{child['id']}/routines", headers=tokens['admin'], json={'activity_name': 'Reading', 'start_minute': 500, 'weekdays': [7]})
    assert bad_day.status_code == 422


def test_child_and_routine_patch_reject_invalid_values_without_database_errors(children_client):
    client, tokens, _ids, _TestingSession = children_client
    child = client.post('/children', headers=tokens['admin'], json={'name': 'Patch validation'}).json()
    invalid_name = client.patch(f"/children/{child['id']}", headers=tokens['admin'], json={'name': None})
    assert invalid_name.status_code == 422, invalid_name.text

    created = client.post(f"/children/{child['id']}/routines", headers=tokens['admin'], json={
        'activity_name': 'Bedtime', 'start_minute': 1410, 'end_minute': 1439, 'weekdays': [0],
    })
    assert created.status_code == 201, created.text
    overflow = client.patch(
        f"/children/{child['id']}/routines/{created.json()['id']}",
        headers=tokens['admin'], json={'duration_minutes': 60},
    )
    assert overflow.status_code == 422, overflow.text


def test_child_date_of_birth_can_be_cleared(children_client):
    client, tokens, _ids, _TestingSession = children_client
    child = client.post('/children', headers=tokens['admin'], json={
        'name': 'DOB check', 'date_of_birth': '2016-02-03',
    }).json()
    cleared = client.patch(f"/children/{child['id']}", headers=tokens['caregiver'], json={'date_of_birth': None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()['date_of_birth'] is None


def test_scheduled_weekly_reports_and_reminders_are_idempotent(children_client, monkeypatch):
    _client, _tokens, ids, TestingSession = children_client
    from app.services import child_routine_scheduler

    with TestingSession() as db:
        family = db.get(Family, ids['family'])
        family.timezone = 'Asia/Kolkata'
        db.add(NotificationPreference(user_id=ids['caregiver'], family_membership_updates=False))
        child = ChildProfile(family_id=family.id, created_by=ids['admin'], name='Scheduler Child')
        db.add(child)
        db.flush()
        db.add(ChildRoutine(
            child_id=child.id, family_id=family.id, activity_name='Reading', category='READING',
            start_minute=600, end_minute=630, weekdays_mask=127, is_active=True,
            created_at=datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc),
        ))
        db.commit()
    monkeypatch.setattr(child_routine_scheduler, 'SessionLocal', TestingSession)
    after_deadline = datetime(2026, 12, 6, 17, 0, tzinfo=timezone.utc)  # Sunday 22:30 in Asia/Kolkata; recovers missed Saturday run
    first = child_routine_scheduler.process_due_jobs(after_deadline)
    second = child_routine_scheduler.process_due_jobs(after_deadline)
    assert first['reports'] == 1
    assert first['reminders'] == 1
    assert second == {'reports': 0, 'reminders': 0, 'festivals': 0}
    with TestingSession() as db:
        reports = list(db.scalars(select(ChildWeeklyReport).where(ChildWeeklyReport.family_id == ids['family'])).all())
        reminders = list(db.scalars(select(NotificationHistory).where(NotificationHistory.event_type == 'child_daily_routine_reminder')).all())
        assert len(reports) == 1
        assert reports[0].week_start == date(2026, 11, 29)
        assert reports[0].total_scheduled == 7
        assert reports[0].completion_percent is None
        assert len(reminders) == 1  # the caregiver opted out of family-update notifications


def test_curated_indian_events_have_year_specific_dates():
    from app.services.festival_events import events_on

    assert [item.name for item in events_on(date(2027, 3, 22))] == ['Holi']
    assert [item.name for item in events_on(date(2027, 8, 17))] == ['Raksha Bandhan']
    assert [item.name for item in events_on(date(2027, 10, 29))] == ['Diwali / Lakshmi Puja']
    assert [item.name for item in events_on(date(2027, 1, 15))] == ['Makar Sankranti', 'Pongal (Thai Pongal)']
    assert events_on(date(2026, 1, 15)) == []  # Conflicting 2026 Pongal sources are not turned into a guessed date.
    assert events_on(date(2028, 3, 22)) == []  # Movable dates are never carried forward as fixed dates.
    assert [item.name for item in events_on(date(2028, 1, 26))] == ['India’s Republic Day']


def test_indian_event_api_is_membership_scoped_and_expires_at_india_midnight(children_client, monkeypatch):
    client, tokens, _ids, _TestingSession = children_client
    with _TestingSession() as db:
        pending = User(name='Pending', email='pending-event@example.com', password_hash=hash_password('password123'))
        db.add(pending)
        db.commit()
        db.refresh(pending)
        pending_token = {'Authorization': f'Bearer {create_access_token(str(pending.id))}'}
    monkeypatch.setattr('app.routers.family.india_today', lambda: date(2027, 8, 17))
    response = client.get('/family/indian-events/today', headers=tokens['admin'])
    assert response.status_code == 200
    payload = response.json()
    assert payload['event_date'] == '2027-08-17'
    assert payload['next_refresh_at'] == '2027-08-17T18:30:00+00:00'
    assert [event['name'] for event in payload['events']] == ['Raksha Bandhan']
    assert payload['events'][0]['date_status'] == 'requires_annual_verification'
    monkeypatch.setattr('app.routers.family.india_today', lambda: date(2027, 8, 18))
    assert client.get('/family/indian-events/today', headers=tokens['admin']).json()['events'] == []
    assert client.get('/family/indian-events/today', headers=tokens['outsider']).status_code == 200
    assert client.get('/family/indian-events/today', headers=pending_token).status_code == 403
    assert client.get('/family/indian-events/today').status_code == 401


def test_festival_event_day_push_targets_approved_international_members_once(children_client, monkeypatch):
    _client, _tokens, ids, TestingSession = children_client
    from app.services import child_routine_scheduler

    with TestingSession() as db:
        family = db.get(Family, ids['family'])
        family.timezone = 'America/Los_Angeles'
        db.add(NotificationPreference(user_id=ids['caregiver'], family_membership_updates=False))
        db.add_all([
            DeviceToken(user_id=ids['admin'], device_token='admin-festival-device', device_platform='web'),
            DeviceToken(user_id=ids['caregiver'], device_token='member-festival-device', device_platform='web'),
            DeviceToken(user_id=ids['outsider'], device_token='unapproved-festival-device', device_platform='web'),
        ])
        pending = User(name='Pending', email='pending-push@example.com', password_hash=hash_password('password123'))
        db.add(pending)
        db.commit()
        db.refresh(pending)
        db.add(DeviceToken(user_id=pending.id, device_token='pending-festival-device', device_platform='web'))
        db.commit()
    monkeypatch.setattr(child_routine_scheduler, 'SessionLocal', TestingSession)
    delivered_tokens = []
    monkeypatch.setattr(
        'app.services.notification_service._send_token',
        lambda token, *_args, **_kwargs: delivered_tokens.append(token) or True,
    )

    # 09:00 IST on Raksha Bandhan; the family timezone is in Los Angeles.
    now = datetime(2027, 8, 17, 3, 30, tzinfo=timezone.utc)
    first = child_routine_scheduler.process_due_jobs(now)
    second = child_routine_scheduler.process_due_jobs(now)
    assert first['festivals'] == 2 and second['festivals'] == 0
    assert delivered_tokens.count('admin-festival-device') == 1
    assert delivered_tokens.count('member-festival-device') == 1
    assert delivered_tokens.count('unapproved-festival-device') == 1  # outsider is approved in a different family
    assert 'pending-festival-device' not in delivered_tokens
    with TestingSession() as db:
        rows = list(db.scalars(select(NotificationHistory).where(
            NotificationHistory.event_type == 'indian_festival_greeting',
        )).all())
        assert len(rows) == 3
        assert {row.entity_id for row in rows} == {'raksha_bandhan:2027-08-17'}
        assert all(row.delivered for row in rows)
        delivery_rows = list(db.scalars(select(FestivalEventDelivery)).all())
        assert len(delivery_rows) == 3
        assert {row.status for row in delivery_rows} == {'delivered'}


def test_festival_push_retry_uses_same_history_and_scheduler_recovers_missed_day(children_client, monkeypatch):
    _client, _tokens, ids, TestingSession = children_client
    from app.services import child_routine_scheduler

    with TestingSession() as db:
        db.add_all([
            DeviceToken(user_id=ids['admin'], device_token='admin-retry-device', device_platform='web'),
            DeviceToken(user_id=ids['caregiver'], device_token='member-retry-device', device_platform='web'),
            DeviceToken(user_id=ids['outsider'], device_token='outsider-retry-device', device_platform='web'),
        ])
        db.commit()
    monkeypatch.setattr(child_routine_scheduler, 'SessionLocal', TestingSession)
    attempts = []
    accept_push = False

    def fake_send(token, *_args, **_kwargs):
        attempts.append(token)
        return accept_push

    monkeypatch.setattr('app.services.notification_service._send_token', fake_send)
    event_day = datetime(2027, 8, 17, 3, 30, tzinfo=timezone.utc)
    assert child_routine_scheduler.process_due_jobs(event_day)['festivals'] == 2
    first_attempts = len(attempts)
    assert first_attempts == 3
    assert child_routine_scheduler.process_due_jobs(event_day + timedelta(seconds=30))['festivals'] == 0
    assert len(attempts) == first_attempts

    accept_push = True
    # Simulate recovery after a scheduler restart on the next India date.
    retry_time = datetime(2027, 8, 18, 3, 30, tzinfo=timezone.utc)
    assert child_routine_scheduler.process_due_jobs(retry_time)['festivals'] == 2
    with TestingSession() as db:
        rows = list(db.scalars(select(NotificationHistory).where(
            NotificationHistory.event_type == 'indian_festival_greeting',
        )).all())
        deliveries = list(db.scalars(select(FestivalEventDelivery)).all())
        assert len(rows) == 3
        assert all(row.delivered for row in rows)
        assert len(deliveries) == 3 and {row.status for row in deliveries} == {'delivered'}
        assert all(row.attempts == 2 for row in deliveries)
    assert len(attempts) == 6
    assert child_routine_scheduler.process_due_jobs(retry_time)['festivals'] == 0
    assert len(attempts) == 6


def test_fcm_sender_builds_notification_payload_for_background_push(monkeypatch):
    from app.services import notification_service

    captured = {}

    class FakeMessaging:
        @staticmethod
        def Notification(title, body):
            return {'title': title, 'body': body}

        @staticmethod
        def WebpushNotification(title, body):
            return {'title': title, 'body': body}

        @staticmethod
        def WebpushConfig(notification):
            return {'notification': notification}

        @staticmethod
        def Message(**kwargs):
            return kwargs

        @staticmethod
        def send(message, app):
            captured['message'] = message
            captured['app'] = app
            return 'test-message-id'

    fake_app = object()
    monkeypatch.setattr(notification_service, 'messaging', FakeMessaging)
    monkeypatch.setattr(notification_service, '_firebase_app', lambda: fake_app)
    assert notification_service._send_token(
        'registered-device-token', 'Happy Diwali!', 'Wishing your family joy.', {'event_type': 'indian_festival_greeting'}
    ) is True
    assert captured['message']['notification'] == {'title': 'Happy Diwali!', 'body': 'Wishing your family joy.'}
    assert captured['message']['webpush']['notification']['title'] == 'Happy Diwali!'
