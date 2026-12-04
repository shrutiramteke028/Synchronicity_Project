import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models import Family, FamilyMember, Invitation, JoinRequest, JoinRequestStatus, User, UserRole


@pytest.fixture
def step5_client():
    engine = create_engine(
        'sqlite://',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        admin_a = User(name='Admin A', email='admin-a@example.com', password_hash=hash_password('password123'))
        member_a = User(name='Member A', email='member-a@example.com', password_hash=hash_password('password123'))
        admin_b = User(name='Admin B', email='admin-b@example.com', password_hash=hash_password('password123'))
        member_b = User(name='Member B', email='member-b@example.com', password_hash=hash_password('password123'))
        db.add_all([admin_a, member_a, admin_b, member_b])
        db.commit()
        for user in (admin_a, member_a, admin_b, member_b):
            db.refresh(user)
        family_a = Family(name='Family A', creator_id=admin_a.id)
        family_b = Family(name='Family B', creator_id=admin_b.id)
        db.add_all([family_a, family_b])
        db.commit()
        db.refresh(family_a)
        db.refresh(family_b)
        db.add_all([
            FamilyMember(family_id=family_a.id, user_id=admin_a.id, role=UserRole.ADMIN),
            FamilyMember(family_id=family_b.id, user_id=admin_b.id, role=UserRole.ADMIN),
            Invitation(family_id=family_a.id, token='family-a-code', created_by=admin_a.id),
            Invitation(family_id=family_b.id, token='family-b-code', created_by=admin_b.id),
        ])
        db.commit()
        tokens = {
            'admin_a': {'Authorization': f'Bearer {create_access_token(str(admin_a.id))}'},
            'member_a': {'Authorization': f'Bearer {create_access_token(str(member_a.id))}'},
            'admin_b': {'Authorization': f'Bearer {create_access_token(str(admin_b.id))}'},
            'member_b': {'Authorization': f'Bearer {create_access_token(str(member_b.id))}'},
        }
        ids = {
            'admin_a': admin_a.id,
            'member_a': member_a.id,
            'admin_b': admin_b.id,
            'member_b': member_b.id,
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


def create_request(client, tokens, code='family-a-code', user='member_a'):
    response = client.post(
        '/family/join-requests',
        headers=tokens[user],
        json={'invitation_code': code},
    )
    assert response.status_code == 201
    return response.json()['id']


def test_only_admin_can_list_pending_requests_and_data_is_real(step5_client):
    client, tokens, ids, _ = step5_client
    request_id = create_request(client, tokens)

    listed = client.get('/family/join-requests', headers=tokens['admin_a'])
    assert listed.status_code == 200
    assert listed.json()['requests'][0]['id'] == request_id
    assert listed.json()['requests'][0]['user_name'] == 'Member A'
    assert listed.json()['requests'][0]['user_email'] == 'member-a@example.com'
    assert listed.json()['requests'][0]['family']['id'] == ids['family_a']

    forbidden = client.get('/family/join-requests', headers=tokens['member_a'])
    assert forbidden.status_code == 403


def test_admin_accept_creates_member_and_invalid_repeat_is_rejected(step5_client):
    client, tokens, ids, TestingSession = step5_client
    request_id = create_request(client, tokens)

    accepted = client.post(f'/family/join-requests/{request_id}/accept', headers=tokens['admin_a'])
    assert accepted.status_code == 200
    assert accepted.json()['status'] == 'APPROVED'

    with TestingSession() as db:
        membership = db.scalar(select(FamilyMember).where(
            FamilyMember.family_id == ids['family_a'],
            FamilyMember.user_id == ids['member_a'],
        ))
        assert membership is not None
        assert membership.role == UserRole.MEMBER
        stored_request = db.get(JoinRequest, request_id)
        assert stored_request.status == JoinRequestStatus.APPROVED
        assert stored_request.reviewed_at is not None

    member_family = client.get('/family/me', headers=tokens['member_a'])
    assert member_family.status_code == 200
    assert member_family.json()['role'] == 'MEMBER'
    repeated = client.post(f'/family/join-requests/{request_id}/accept', headers=tokens['admin_a'])
    assert repeated.status_code == 409


def test_admin_reject_does_not_create_membership_and_repeat_is_rejected(step5_client):
    client, tokens, ids, TestingSession = step5_client
    request_id = create_request(client, tokens, code='family-b-code', user='member_b')

    rejected = client.post(f'/family/join-requests/{request_id}/reject', headers=tokens['admin_b'])
    assert rejected.status_code == 200
    assert rejected.json()['status'] == 'REJECTED'
    with TestingSession() as db:
        assert db.get(JoinRequest, request_id).status == JoinRequestStatus.REJECTED
        assert db.scalar(select(FamilyMember).where(
            FamilyMember.family_id == ids['family_b'],
            FamilyMember.user_id == ids['member_b'],
        )) is None
    repeated = client.post(f'/family/join-requests/{request_id}/reject', headers=tokens['admin_b'])
    assert repeated.status_code == 409


def test_admin_cannot_manage_another_family_request(step5_client):
    client, tokens, _ids, _ = step5_client
    request_id = create_request(client, tokens)
    cross_family_accept = client.post(
        f'/family/join-requests/{request_id}/accept',
        headers=tokens['admin_b'],
    )
    cross_family_reject = client.post(
        f'/family/join-requests/{request_id}/reject',
        headers=tokens['admin_b'],
    )
    assert cross_family_accept.status_code == 403
    assert cross_family_reject.status_code == 403


def test_admin_can_list_and_remove_normal_members_but_not_self(step5_client):
    client, tokens, ids, TestingSession = step5_client
    request_id = create_request(client, tokens)
    assert client.post(f'/family/join-requests/{request_id}/accept', headers=tokens['admin_a']).status_code == 200

    members = client.get('/family/members', headers=tokens['admin_a'])
    assert members.status_code == 200
    assert {member['user_id'] for member in members.json()['members']} == {ids['admin_a'], ids['member_a']}

    removed = client.delete(f"/family/members/{ids['member_a']}", headers=tokens['admin_a'])
    assert removed.status_code == 200
    with TestingSession() as db:
        assert db.scalar(select(FamilyMember).where(
            FamilyMember.family_id == ids['family_a'],
            FamilyMember.user_id == ids['member_a'],
        )) is None

    self_remove = client.delete(f"/family/members/{ids['admin_a']}", headers=tokens['admin_a'])
    assert self_remove.status_code == 409
    cross_family_remove = client.delete(
        f"/family/members/{ids['admin_b']}",
        headers=tokens['admin_a'],
    )
    assert cross_family_remove.status_code == 404
    member_forbidden = client.delete(f"/family/members/{ids['admin_a']}", headers=tokens['member_a'])
    assert member_forbidden.status_code == 403


def test_normal_member_cannot_accept_or_reject_requests(step5_client):
    client, tokens, _ids, _ = step5_client
    request_id = create_request(client, tokens)
    assert client.post(f'/family/join-requests/{request_id}/accept', headers=tokens['member_a']).status_code == 403
    assert client.post(f'/family/join-requests/{request_id}/reject', headers=tokens['member_a']).status_code == 403
