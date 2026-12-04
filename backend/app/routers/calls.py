from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import get_current_membership, get_current_user
from app.db.database import get_db
from app.models import FamilyCall, FamilyCallParticipant, FamilyMember, User
from app.schemas.calls import ActiveCallResponse, CallDetails, CallJoinResponse, CallParticipantResponse
from app.services.daily_service import DailyApiError, create_meeting_token, create_private_room, room_url
from app.services.notification_service import family_recipient_ids, notify_users

router = APIRouter(prefix='/calls', tags=['calls'])


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _details(call: FamilyCall, db: Session) -> CallDetails:
    participants = db.scalars(
        select(FamilyCallParticipant).where(FamilyCallParticipant.call_id == call.id).order_by(FamilyCallParticipant.joined_at)
    ).all()
    return CallDetails(
        id=call.id,
        family_id=call.family_id,
        initiated_by=call.initiated_by,
        status=call.status,
        started_at=call.started_at,
        ended_at=call.ended_at,
        room_expires_at=call.room_expires_at,
        participants=[CallParticipantResponse.model_validate(item) for item in participants],
    )


def _family_call(call_id: int, current: User, db: Session) -> tuple[FamilyCall, FamilyMember]:
    call = db.get(FamilyCall, call_id)
    membership = get_current_membership(db, current.id)
    if call is None or membership is None or call.family_id != membership.family_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Family call not found')
    return call, membership


def _join_response(call: FamilyCall, current: User, db: Session) -> CallJoinResponse:
    settings = get_settings()
    try:
        token = create_meeting_token(call.room_name, current.id, current.name, call.room_expires_at)
    except (DailyApiError, RuntimeError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    participant = db.scalar(select(FamilyCallParticipant).where(FamilyCallParticipant.call_id == call.id, FamilyCallParticipant.user_id == current.id))
    if participant is None:
        db.add(FamilyCallParticipant(call_id=call.id, user_id=current.id))
    else:
        participant.left_at = None
    db.commit()
    db.refresh(call)
    return CallJoinResponse(
        call=_details(call, db),
        room_url=room_url(call.room_name),
        meeting_token=token,
        token_expires_at=call.room_expires_at,
    )


@router.post('/start', response_model=CallJoinResponse, status_code=status.HTTP_201_CREATED)
def start_call(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CallJoinResponse:
    membership = get_current_membership(db, current.id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Family membership is required')
    now = datetime.now(timezone.utc)
    active_calls = db.scalars(
        select(FamilyCall).where(
            FamilyCall.family_id == membership.family_id,
            FamilyCall.status == 'ACTIVE',
        ).order_by(FamilyCall.started_at.desc())
    ).all()
    active = next((item for item in active_calls if _as_utc(item.room_expires_at) > now), None)
    if active is not None:
        return _join_response(active, current, db)

    settings = get_settings()
    expires_at = now + timedelta(seconds=max(300, settings.daily_token_expiry_seconds))
    room_name = f'synch-family-{membership.family_id}-{uuid4().hex[:20]}'
    member_count = db.query(FamilyMember).filter(FamilyMember.family_id == membership.family_id).count()
    try:
        create_private_room(room_name, expires_at, member_count)
    except (DailyApiError, RuntimeError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    call = FamilyCall(
        family_id=membership.family_id,
        room_name=room_name,
        initiated_by=current.id,
        status='ACTIVE',
        room_expires_at=expires_at,
    )
    db.add(call)
    db.commit()
    db.refresh(call)
    result = _join_response(call, current, db)
    notify_users(
        db,
        recipient_ids=family_recipient_ids(db, membership.family_id),
        family_id=membership.family_id,
        category='family_membership_updates',
        event_type='family_call_invitation',
        title='Family call started',
        body=f'{current.name} started a family call.',
        entity_id=str(call.id),
        deep_link=f'synchronicity://family/{membership.family_id}/call/{call.id}',
        exclude_user_id=current.id,
    )
    return result


@router.post('/{call_id}/join', response_model=CallJoinResponse)
def join_call(call_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CallJoinResponse:
    call, _membership = _family_call(call_id, current, db)
    if call.status != 'ACTIVE' or _as_utc(call.room_expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail='This family call is no longer active')
    return _join_response(call, current, db)


@router.post('/{call_id}/leave', response_model=CallDetails)
def leave_call(call_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CallDetails:
    call, _membership = _family_call(call_id, current, db)
    participant = db.scalar(select(FamilyCallParticipant).where(FamilyCallParticipant.call_id == call.id, FamilyCallParticipant.user_id == current.id))
    if participant is not None:
        participant.left_at = datetime.now(timezone.utc)
    db.flush()
    active_count = db.query(FamilyCallParticipant).filter(FamilyCallParticipant.call_id == call.id, FamilyCallParticipant.left_at.is_(None)).count()
    if active_count == 0 and call.status == 'ACTIVE':
        call.status = 'ENDED'
        call.ended_at = datetime.now(timezone.utc)
    db.add(call)
    db.commit()
    db.refresh(call)
    return _details(call, db)


@router.get('/active', response_model=ActiveCallResponse)
def active_call(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ActiveCallResponse:
    membership = get_current_membership(db, current.id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Family membership is required')
    now = datetime.now(timezone.utc)
    calls = db.scalars(
        select(FamilyCall).where(FamilyCall.family_id == membership.family_id, FamilyCall.status == 'ACTIVE').order_by(FamilyCall.started_at.desc())
    ).all()
    call = next((item for item in calls if _as_utc(item.room_expires_at) > now), None)
    return ActiveCallResponse(call=_details(call, db) if call else None)


@router.get('/{call_id}', response_model=CallDetails)
def get_call(call_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CallDetails:
    call, _membership = _family_call(call_id, current, db)
    return _details(call, db)
