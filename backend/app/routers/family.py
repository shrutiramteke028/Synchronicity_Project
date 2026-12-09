import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_membership, get_current_user
from app.db.database import get_db
from app.models import (
    Family,
    FamilyMember,
    Invitation,
    JoinRequest,
    JoinRequestStatus,
    User,
    UserRole,
)
from app.schemas.family import (
    FamilyCreateRequest,
    FamilyCreateResponse,
    AdminJoinRequestListResponse,
    AdminJoinRequestResponse,
    FamilyMemberListResponse,
    FamilyMemberResponse,
    FamilyMembershipResponse,
    FamilyResponse,
    InvitationResponse,
    InvitationValidationResponse,
    JoinRequestCreateRequest,
    JoinRequestResponse,
    MyJoinRequestResponse,
)
from app.services.google_calendar_service import connection_is_usable
from app.services.festival_events import INDIA_TIMEZONE, events_on, india_today
from app.services.notification_service import family_recipient_ids, notify_users

router = APIRouter(prefix='/family', tags=['family'])


class FamilyTimezoneUpdate(BaseModel):
    timezone: str = Field(min_length=1, max_length=64)

    @field_validator('timezone')
    @classmethod
    def valid_iana_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError('timezone must be a valid IANA timezone') from exc
        return value



def _invitation_response(invitation: Invitation) -> InvitationResponse:
    return InvitationResponse(
        id=invitation.id,
        family_id=invitation.family_id,
        code=invitation.token,
        link=f'synchronicity.app/join/{invitation.token}',
        expires_at=invitation.expires_at,
    )


def _find_valid_invitation(code: str, db: Session) -> Invitation:
    invitation = db.scalar(select(Invitation).where(Invitation.token == code.strip()))
    if invitation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='This invitation link is invalid or has expired',
        )
    if invitation.expires_at is not None:
        expires_at = invitation.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='This invitation link is invalid or has expired',
            )
    return invitation


def _current_membership(current: User, db: Session) -> FamilyMember | None:
    return get_current_membership(db, current.id)


@router.get('/indian-events/today')
def get_indian_events_today(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if _current_membership(current, db) is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Approved family membership is required')
    event_day = india_today()
    next_midnight = datetime.combine(event_day + timedelta(days=1), datetime.min.time()).replace(tzinfo=INDIA_TIMEZONE)
    return {
        'event_date': event_day.isoformat(),
        'next_refresh_at': next_midnight.astimezone(timezone.utc).isoformat(),
        'events': [
            {
                'key': event.key,
                'name': event.name,
                'date': event.day.isoformat(),
                'category': event.category,
                'greeting': event.greeting,
                'date_status': event.date_status,
                'note': event.note or None,
                'sources': list(event.sources),
            }
            for event in events_on(event_day)
        ],
    }


def _require_admin(current: User, db: Session) -> FamilyMember:
    membership = _current_membership(current, db)
    if membership is None or membership.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Admin access is required',
        )
    return membership


def _join_request_response(join_request: JoinRequest) -> JoinRequestResponse:
    return JoinRequestResponse(
        id=join_request.id,
        family=FamilyResponse.model_validate(join_request.family),
        status=join_request.status,
        created_at=join_request.created_at,
        reviewed_at=join_request.reviewed_at,
    )


def _admin_join_request_response(
    join_request: JoinRequest,
    user: User,
) -> AdminJoinRequestResponse:
    return AdminJoinRequestResponse(
        id=join_request.id,
        family=FamilyResponse.model_validate(join_request.family),
        status=join_request.status,
        created_at=join_request.created_at,
        reviewed_at=join_request.reviewed_at,
        user_id=user.id,
        user_name=user.name,
        user_email=user.email,
    )


def _family_member_response(member: FamilyMember, user: User) -> FamilyMemberResponse:
    return FamilyMemberResponse(
        id=member.id,
        user_id=user.id,
        name=user.name,
        email=user.email,
        role=member.role,
        joined_at=member.joined_at,
        current_timezone=user.current_timezone,
        availability=user.availability,
        google_calendar_connected=connection_is_usable(user.google_calendar_connection),
        emergency_busy=user.emergency_busy,
    )


@router.get('/me', response_model=FamilyMembershipResponse)
def get_my_family(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyMembershipResponse:
    membership = _current_membership(current, db)
    if membership is None:
        return FamilyMembershipResponse(has_family=False)

    return FamilyMembershipResponse(
        has_family=True,
        family=FamilyResponse.model_validate(membership.family),
        role=membership.role,
    )


@router.post('', response_model=FamilyCreateResponse, status_code=status.HTTP_201_CREATED)
def create_family(
    payload: FamilyCreateRequest,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyCreateResponse:
    family_name = payload.name.strip()
    if not family_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail='Family name is required',
        )

    existing = db.scalar(
        select(FamilyMember)
        .where(FamilyMember.user_id == current.id)
        .order_by(FamilyMember.id)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='You already belong to a family',
        )

    family = Family(name=family_name, creator_id=current.id)
    db.add(family)
    db.flush()

    membership = FamilyMember(
        family_id=family.id,
        user_id=current.id,
        role=UserRole.ADMIN,
    )
    db.add(membership)
    invitation = Invitation(
        family_id=family.id,
        token=secrets.token_urlsafe(32),
        created_by=current.id,
    )
    db.add(invitation)
    db.commit()
    db.refresh(family)
    db.refresh(invitation)

    return FamilyCreateResponse(
        family=FamilyResponse.model_validate(family),
        role=membership.role,
        invitation=_invitation_response(invitation),
    )


@router.get(
    '/invitations/me',
    response_model=InvitationResponse,
)
def get_my_invitation(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    membership = get_current_membership(db, current.id)
    if membership is None or membership.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='No admin family invitation is available',
        )
    invitation = db.scalar(
        select(Invitation)
        .where(Invitation.family_id == membership.family_id)
        .order_by(Invitation.id)
    )
    if invitation is None:
        invitation = Invitation(
            family_id=membership.family_id,
            token=secrets.token_urlsafe(32),
            created_by=current.id,
        )
        db.add(invitation)
        db.commit()
        db.refresh(invitation)
    return _invitation_response(invitation)


@router.get(
    '/invitations/{code}',
    response_model=InvitationValidationResponse,
)
def validate_invitation(
    code: str,
    db: Session = Depends(get_db),
) -> InvitationValidationResponse:
    invitation = _find_valid_invitation(code, db)
    return InvitationValidationResponse(
        family=FamilyResponse.model_validate(invitation.family),
    )


@router.post(
    '/join-requests',
    response_model=JoinRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_join_request(
    payload: JoinRequestCreateRequest,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JoinRequestResponse:
    invitation = _find_valid_invitation(payload.invitation_code, db)
    family_id = invitation.family_id

    membership = get_current_membership(db, current.id)
    if membership is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                'You already belong to this family'
                if membership.family_id == family_id
                else 'You already belong to a family'
            ),
        )

    pending = db.scalar(
        select(JoinRequest).where(
            JoinRequest.family_id == family_id,
            JoinRequest.user_id == current.id,
            JoinRequest.status == JoinRequestStatus.PENDING,
        )
    )
    if pending is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Your request to join this family is already pending',
        )

    join_request = JoinRequest(
        family_id=family_id,
        user_id=current.id,
        status=JoinRequestStatus.PENDING,
    )
    db.add(join_request)
    db.commit()
    db.refresh(join_request)
    notify_users(
        db,
        recipient_ids=family_recipient_ids(db, family_id),
        family_id=family_id,
        category='family_membership_updates',
        event_type='join_request_created',
        title='New family join request',
        body=f'{current.name} requested to join your family.',
        entity_id=str(join_request.id),
        deep_link=f'synchronicity://family/{family_id}/members',
        exclude_user_id=current.id,
    )
    return _join_request_response(join_request)


@router.get('/join-request/me', response_model=MyJoinRequestResponse)
def get_my_join_request(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MyJoinRequestResponse:
    join_request = db.scalar(
        select(JoinRequest)
        .where(JoinRequest.user_id == current.id)
        .order_by(JoinRequest.id.desc())
    )
    if join_request is None:
        return MyJoinRequestResponse(has_request=False)
    return MyJoinRequestResponse(
        has_request=True,
        request=_join_request_response(join_request),
    )


@router.get('/join-requests', response_model=AdminJoinRequestListResponse)
def list_pending_join_requests(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AdminJoinRequestListResponse:
    membership = _require_admin(current, db)
    rows = db.execute(
        select(JoinRequest, User)
        .join(User, User.id == JoinRequest.user_id)
        .where(
            JoinRequest.family_id == membership.family_id,
            JoinRequest.status == JoinRequestStatus.PENDING,
        )
        .order_by(JoinRequest.created_at, JoinRequest.id)
    ).all()
    return AdminJoinRequestListResponse(
        requests=[_admin_join_request_response(request, user) for request, user in rows]
    )


@router.post(
    '/join-requests/{request_id}/accept',
    response_model=AdminJoinRequestResponse,
)
def accept_join_request(
    request_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AdminJoinRequestResponse:
    membership = _require_admin(current, db)
    row = db.execute(
        select(JoinRequest, User)
        .join(User, User.id == JoinRequest.user_id)
        .where(JoinRequest.id == request_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='Join request not found',
        )
    join_request, user = row
    if join_request.family_id != membership.family_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='You cannot manage a request from another family',
        )
    if join_request.status != JoinRequestStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Only pending join requests can be accepted',
        )
    existing = db.scalar(
        select(FamilyMember).where(
            FamilyMember.family_id == join_request.family_id,
            FamilyMember.user_id == join_request.user_id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='The requesting user is already a family member',
        )
    join_request.status = JoinRequestStatus.APPROVED
    join_request.reviewed_at = datetime.now(timezone.utc)
    db.add(
        FamilyMember(
            family_id=join_request.family_id,
            user_id=join_request.user_id,
            role=UserRole.MEMBER,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='The requesting user is already a family member',
        ) from None
    db.refresh(join_request)
    notify_users(
        db,
        recipient_ids=family_recipient_ids(db, membership.family_id),
        family_id=membership.family_id,
        category='family_membership_updates',
        event_type='member_joined',
        title='New family member',
        body=f'{user.name} joined your family.',
        entity_id=str(user.id),
        deep_link=f'synchronicity://family/{membership.family_id}/members',
    )
    return _admin_join_request_response(join_request, user)


@router.post(
    '/join-requests/{request_id}/reject',
    response_model=AdminJoinRequestResponse,
)
def reject_join_request(
    request_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AdminJoinRequestResponse:
    membership = _require_admin(current, db)
    row = db.execute(
        select(JoinRequest, User)
        .join(User, User.id == JoinRequest.user_id)
        .where(JoinRequest.id == request_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='Join request not found',
        )
    join_request, user = row
    if join_request.family_id != membership.family_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='You cannot manage a request from another family',
        )
    if join_request.status != JoinRequestStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Only pending join requests can be rejected',
        )
    join_request.status = JoinRequestStatus.REJECTED
    join_request.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(join_request)
    return _admin_join_request_response(join_request, user)


@router.get('/members', response_model=FamilyMemberListResponse)
def list_family_members(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyMemberListResponse:
    membership = _current_membership(current, db)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Family membership is required',
        )
    family = db.get(Family, membership.family_id)
    rows = db.execute(
        select(FamilyMember, User)
        .join(User, User.id == FamilyMember.user_id)
        .where(FamilyMember.family_id == membership.family_id)
        .order_by(FamilyMember.role, FamilyMember.joined_at, FamilyMember.id)
    ).all()
    return FamilyMemberListResponse(
        family=FamilyResponse.model_validate(family),
        members=[_family_member_response(member, user) for member, user in rows],
    )


@router.delete('/members/{user_id}', response_model=FamilyMemberResponse)
def remove_family_member(
    user_id: int,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyMemberResponse:
    membership = _require_admin(current, db)
    if user_id == current.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='You cannot remove yourself as the family admin',
        )
    row = db.execute(
        select(FamilyMember, User)
        .join(User, User.id == FamilyMember.user_id)
        .where(
            FamilyMember.family_id == membership.family_id,
            FamilyMember.user_id == user_id,
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='Family member not found',
        )
    member, user = row
    if member.role != UserRole.MEMBER:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Only normal members can be removed',
        )
    result = _family_member_response(member, user)
    db.delete(member)
    db.commit()
    notify_users(
        db,
        recipient_ids=family_recipient_ids(db, membership.family_id),
        family_id=membership.family_id,
        category='family_membership_updates',
        event_type='member_removed',
        title='Family membership updated',
        body=f'{user.name} was removed from your family.',
        entity_id=str(user.id),
        deep_link=f'synchronicity://family/{membership.family_id}/members',
        exclude_user_id=user.id,
    )
    return result


@router.patch('/timezone')
def update_family_timezone(payload: FamilyTimezoneUpdate, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    membership = get_current_membership(db, current.id)
    if membership is None:
        raise HTTPException(status_code=403, detail='Approved family membership is required')
    family = db.get(Family, membership.family_id)
    if family is None:
        raise HTTPException(status_code=404, detail='Family not found')
    family.timezone = payload.timezone
    db.commit()
    return {'family_id': family.id, 'timezone': family.timezone}
