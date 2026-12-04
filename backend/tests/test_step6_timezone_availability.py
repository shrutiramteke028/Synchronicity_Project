import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import AvailabilityStatus, Family, FamilyMember, User, UserRole


@pytest.fixture
def step6_client():
    engine = create_engine(
        'sqlite://',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        admin_a = User(name='Admin A', email='step6-admin-a@example.com', password_hash=hash_password('password123'))
        member_a = User(name='Member A', email='step6-member-a@example.com', password_hash=hash_password('password123'))
        admin_b = User(name='Admin B', email='step6-admin-b@example.com', password_hash=hash_password('password123'))
        db.add_all([admin_a, member_a, admin_b])
        db.commit()
        for user in (admin_a, member_a, admin_b):
            db.refresh(user)
        family_a = Family(name='Family A', creator_id=admin_a.id)
        family_b = Family(name='Family B', creator_id=admin_b.id)
        db.add_all([family_a, family_b])
        db.commit()
        db.refresh(family_a)
        db.refresh(family_b)
        db.add_all([
            FamilyMember(family_id=family_a.id, user_id=admin_a.id, role=UserRole.ADMIN),
            FamilyMember(family_id=family_a.id, user_id=member_a.id, role=UserRole.MEMBER),
            FamilyMember(family_id=family_b.id, user_id=admin_b.id, role=UserRole.ADMIN),
        ])
        db.commit()
        tokens = {
            'admin_a': {'Authorization': f'Bearer {create_access_token(str(admin_a.id))}'},
            'member_a': {'Authorization': f'Bearer {create_access_token(str(member_a.id))}'},
            'admin_b': {'Authorization': f'Bearer {create_access_token(str(admin_b.id))}'},
        }
        ids = {
            'admin_a': admin_a.id,
            'member_a': member_a.id,
            'admin_b': admin_b.id,
            'family_a': family_a.id,
            'family_b': family_b.id,
        }

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client, tokens, ids, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_unauthenticated_availability_and_family_members_are_rejected(step6_client):
    client, _, _, _ = step6_client
    assert client.get('/availability/me').status_code == 401
    assert client.patch('/availability/me', json={'availability': 'BUSY'}).status_code == 401
    assert client.get('/family/members').status_code == 401


def test_timezone_and_availability_update_persist(step6_client):
    client, tokens, ids, TestingSession = step6_client
    initial = client.get('/availability/me', headers=tokens['member_a'])
    assert initial.status_code == 200
    assert initial.json()['current_timezone'] == 'UTC'
    assert initial.json()['availability'] == 'AVAILABLE'
    assert initial.json()['timezone_setup_completed'] is False

    updated = client.patch(
        '/availability/me',
        headers=tokens['member_a'],
        json={
            'current_timezone': 'Africa/Nairobi',
            'home_timezone': 'Asia/Kolkata',
            'availability': 'BUSY',
        },
    )
    assert updated.status_code == 200
    assert updated.json() == {
        'home_timezone': 'Asia/Kolkata',
        'current_timezone': 'Africa/Nairobi',
        'availability': 'BUSY',
        'timezone_setup_completed': True,
    }

    with TestingSession() as db:
        user = db.get(User, ids['member_a'])
        assert user.home_timezone == 'Asia/Kolkata'
        assert user.current_timezone == 'Africa/Nairobi'
        assert user.availability == AvailabilityStatus.BUSY
        assert user.timezone_setup_completed is True

    reloaded = client.get('/availability/me', headers=tokens['member_a'])
    assert reloaded.json()['current_timezone'] == 'Africa/Nairobi'
    assert reloaded.json()['availability'] == 'BUSY'
    assert reloaded.json()['timezone_setup_completed'] is True


@pytest.mark.parametrize(
    'timezone',
    [
        'Asia/Kolkata',
        'Asia/Dubai',
        'Africa/Nairobi',
        'Europe/London',
        'America/New_York',
        'America/Los_Angeles',
        'Australia/Sydney',
        'UTC',
    ],
)
def test_supported_iana_timezones_are_accepted_and_complete_setup(step6_client, timezone):
    client, tokens, _, _ = step6_client
    response = client.patch(
        '/availability/me',
        headers=tokens['member_a'],
        json={'current_timezone': timezone, 'home_timezone': timezone},
    )
    assert response.status_code == 200
    assert response.json()['current_timezone'] == timezone
    assert response.json()['home_timezone'] == timezone
    assert response.json()['timezone_setup_completed'] is True


def test_invalid_timezone_and_availability_are_rejected(step6_client):
    client, tokens, _, _ = step6_client
    invalid_timezone = client.patch(
        '/availability/me',
        headers=tokens['member_a'],
        json={'current_timezone': 'Not/A_Timezone'},
    )
    assert invalid_timezone.status_code == 422
    assert 'Invalid IANA timezone' in invalid_timezone.json()['detail']

    invalid_availability = client.patch(
        '/availability/me',
        headers=tokens['member_a'],
        json={'availability': 'MAYBE_NOT_A_STATE'},
    )
    assert invalid_availability.status_code == 422

    empty_update = client.patch('/availability/me', headers=tokens['member_a'], json={})
    assert empty_update.status_code == 422


def test_family_member_list_is_shared_and_contains_real_status_data(step6_client):
    client, tokens, ids, _ = step6_client
    client.patch(
        '/availability/me',
        headers=tokens['admin_a'],
        json={'current_timezone': 'Asia/Kolkata', 'availability': 'AVAILABLE'},
    )
    client.patch(
        '/availability/me',
        headers=tokens['member_a'],
        json={'current_timezone': 'Africa/Nairobi', 'availability': 'BUSY'},
    )

    admin_view = client.get('/family/members', headers=tokens['admin_a'])
    member_view = client.get('/family/members', headers=tokens['member_a'])
    assert admin_view.status_code == 200
    assert member_view.status_code == 200
    assert admin_view.json() == member_view.json()
    assert admin_view.json()['family']['id'] == ids['family_a']
    by_user = {item['user_id']: item for item in admin_view.json()['members']}
    assert by_user[ids['admin_a']]['current_timezone'] == 'Asia/Kolkata'
    assert by_user[ids['admin_a']]['availability'] == 'AVAILABLE'
    assert by_user[ids['member_a']]['current_timezone'] == 'Africa/Nairobi'
    assert by_user[ids['member_a']]['availability'] == 'BUSY'


def test_cross_family_member_data_is_not_exposed(step6_client):
    client, tokens, ids, _ = step6_client
    response = client.get('/family/members', headers=tokens['admin_b'])
    assert response.status_code == 200
    assert response.json()['family']['id'] == ids['family_b']
    assert {item['user_id'] for item in response.json()['members']} == {ids['admin_b']}
    assert ids['admin_a'] not in {item['user_id'] for item in response.json()['members']}
    assert ids['member_a'] not in {item['user_id'] for item in response.json()['members']}
