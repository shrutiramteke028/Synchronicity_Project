import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.dependencies import get_current_user
from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import Family, FamilyMember, User, UserRole


@pytest.fixture
def family_client():
    engine = create_engine(
        'sqlite://',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with TestingSession() as setup_db:
        user = User(
            name='Ishvari',
            email='ishvari@example.com',
            password_hash=hash_password('password123'),
        )
        setup_db.add(user)
        setup_db.commit()
        setup_db.refresh(user)
        token = create_access_token(str(user.id))

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client, {'Authorization': f'Bearer {token}'}, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_unauthenticated_family_requests_are_rejected(family_client):
    client, _, _ = family_client

    assert client.get('/family/me').status_code == 401
    assert client.post('/family', json={'name': 'The Ramteke Family'}).status_code == 401


def test_user_without_family_gets_clear_empty_response(family_client):
    client, headers, _ = family_client

    response = client.get('/family/me', headers=headers)

    assert response.status_code == 200
    assert response.json() == {'has_family': False, 'family': None, 'role': None}


def test_authenticated_profile_endpoint_supports_session_restoration(family_client):
    client, headers, _ = family_client

    response = client.get('/auth/me', headers=headers)

    assert response.status_code == 200
    assert response.json()['email'] == 'ishvari@example.com'


def test_create_family_creates_admin_membership_and_can_be_retrieved(family_client):
    client, headers, TestingSession = family_client

    created = client.post(
        '/family',
        headers=headers,
        json={'name': 'The Ramteke Family'},
    )

    assert created.status_code == 201
    body = created.json()
    assert body['family']['name'] == 'The Ramteke Family'
    assert body['role'] == 'ADMIN'

    with TestingSession() as db:
        family = db.scalar(select(Family).where(Family.name == 'The Ramteke Family'))
        assert family is not None
        membership = db.scalar(
            select(FamilyMember).where(FamilyMember.family_id == family.id)
        )
        assert membership is not None
        assert membership.role == UserRole.ADMIN
        assert membership.user_id == family.creator_id

    retrieved = client.get('/family/me', headers=headers)
    assert retrieved.status_code == 200
    assert retrieved.json()['has_family'] is True
    assert retrieved.json()['family']['name'] == 'The Ramteke Family'
    assert retrieved.json()['role'] == 'ADMIN'


def test_user_cannot_create_a_second_family(family_client):
    client, headers, _ = family_client
    first = client.post('/family', headers=headers, json={'name': 'First Family'})
    second = client.post('/family', headers=headers, json={'name': 'Second Family'})

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()['detail'] == 'You already belong to a family'


def test_invalid_family_name_is_rejected(family_client):
    client, headers, _ = family_client

    response = client.post('/family', headers=headers, json={'name': ''})

    assert response.status_code == 422
