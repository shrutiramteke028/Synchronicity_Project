import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.dependencies import get_current_user
from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import FamilyMember, Invitation, JoinRequest, JoinRequestStatus, User


@pytest.fixture
def step4_client():
    engine = create_engine(
        'sqlite://',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as setup_db:
        admin = User(
            name='Admin',
            email='admin@example.com',
            password_hash=hash_password('password123'),
        )
        member = User(
            name='Member',
            email='member@example.com',
            password_hash=hash_password('password123'),
        )
        setup_db.add_all([admin, member])
        setup_db.commit()
        setup_db.refresh(admin)
        setup_db.refresh(member)
        tokens = {
            'admin': {'Authorization': f'Bearer {create_access_token(str(admin.id))}'},
            'member': {'Authorization': f'Bearer {create_access_token(str(member.id))}'},
        }

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client, tokens, TestingSession
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_create_family_returns_secure_invitation_and_retrieves_it(step4_client):
    client, tokens, TestingSession = step4_client

    response = client.post(
        '/family',
        headers=tokens['admin'],
        json={'name': 'The Ramteke Family'},
    )
    assert response.status_code == 201
    body = response.json()
    invitation = body['invitation']
    assert body['role'] == 'ADMIN'
    assert invitation['family_id'] == body['family']['id']
    assert invitation['code']
    assert len(invitation['code']) >= 32
    assert invitation['link'] == f"synchronicity.app/join/{invitation['code']}"

    with TestingSession() as db:
        stored = db.scalar(select(Invitation).where(Invitation.token == invitation['code']))
        assert stored is not None
        assert stored.family_id == body['family']['id']
        assert stored.created_by == body['family']['creator_id']

    retrieved = client.get('/family/invitations/me', headers=tokens['admin'])
    assert retrieved.status_code == 200
    assert retrieved.json()['code'] == invitation['code']


def test_invitation_validation_is_public_and_identifies_only_the_family(step4_client):
    client, tokens, _ = step4_client
    created = client.post(
        '/family',
        headers=tokens['admin'],
        json={'name': 'Validated Family'},
    )
    code = created.json()['invitation']['code']

    response = client.get(f'/family/invitations/{code}')
    assert response.status_code == 200
    assert response.json() == {
        'family': {
            'id': created.json()['family']['id'],
            'name': 'Validated Family',
            'creator_id': created.json()['family']['creator_id'],
            'timezone': 'UTC',
        }
    }
    assert client.get('/family/invitations/not-a-real-code').status_code == 404


def test_member_join_request_is_pending_and_not_a_membership(step4_client):
    client, tokens, TestingSession = step4_client
    created = client.post(
        '/family',
        headers=tokens['admin'],
        json={'name': 'Pending Family'},
    )
    family_id = created.json()['family']['id']
    code = created.json()['invitation']['code']

    response = client.post(
        '/family/join-requests',
        headers=tokens['member'],
        json={'invitation_code': code},
    )
    assert response.status_code == 201
    assert response.json()['status'] == 'PENDING'
    assert response.json()['family']['id'] == family_id

    persisted = client.get('/family/join-request/me', headers=tokens['member'])
    assert persisted.status_code == 200
    assert persisted.json()['has_request'] is True
    assert persisted.json()['request']['status'] == 'PENDING'

    with TestingSession() as db:
        request = db.scalar(select(JoinRequest).where(JoinRequest.family_id == family_id))
        assert request is not None
        assert request.status == JoinRequestStatus.PENDING
        membership = db.scalar(
            select(FamilyMember).where(
                FamilyMember.family_id == family_id,
                FamilyMember.user_id == request.user_id,
            )
        )
        assert membership is None


def test_duplicate_pending_requests_and_existing_members_are_rejected(step4_client):
    client, tokens, _ = step4_client
    created = client.post(
        '/family',
        headers=tokens['admin'],
        json={'name': 'Duplicate Safe Family'},
    )
    code = created.json()['invitation']['code']

    first = client.post(
        '/family/join-requests',
        headers=tokens['member'],
        json={'invitation_code': code},
    )
    second = client.post(
        '/family/join-requests',
        headers=tokens['member'],
        json={'invitation_code': code},
    )
    assert first.status_code == 201
    assert second.status_code == 409
    assert 'already pending' in second.json()['detail']

    admin_request = client.post(
        '/family/join-requests',
        headers=tokens['admin'],
        json={'invitation_code': code},
    )
    assert admin_request.status_code == 409
    assert admin_request.json()['detail'] == 'You already belong to this family'


def test_join_request_uses_invitation_not_a_client_supplied_family_id(step4_client):
    client, tokens, _ = step4_client
    response = client.post(
        '/family/join-requests',
        headers=tokens['member'],
        json={'invitation_code': 'invalid', 'family_id': 999999},
    )
    assert response.status_code == 422
    assert 'extra_forbidden' in response.text
