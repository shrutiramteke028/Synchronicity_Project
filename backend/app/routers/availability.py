from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_membership, get_current_user
from app.db.database import get_db
from app.models import FamilyMember, User
from app.schemas.family import AvailabilityResponse, AvailabilityUpdateRequest
from app.services.availability_prediction import record_observation
from app.services.realtime import broadcast_user_availability
from app.services.notification_service import notify_availability_change

router = APIRouter(prefix='/availability', tags=['availability'])

_IANA_TIMEZONES = frozenset(available_timezones()) | {'UTC'}


def _validate_timezone(value: str) -> str:
    timezone = value.strip()
    if timezone not in _IANA_TIMEZONES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f'Invalid IANA timezone: {value}',
        )
    return timezone


def _response(user: User) -> AvailabilityResponse:
    return AvailabilityResponse(
        home_timezone=user.home_timezone,
        current_timezone=user.current_timezone,
        availability=user.availability,
        timezone_setup_completed=user.timezone_setup_completed,
        sleep_start_minutes=user.sleep_start_minutes,
        sleep_end_minutes=user.sleep_end_minutes,
    )


@router.get('/me', response_model=AvailabilityResponse, response_model_exclude_none=True)
def get_my_availability(
    current: User = Depends(get_current_user),
) -> AvailabilityResponse:
    return _response(current)


@router.patch('/me', response_model=AvailabilityResponse, response_model_exclude_none=True)
@router.put('/me', response_model=AvailabilityResponse, response_model_exclude_none=True)
async def update_my_availability(
    payload: AvailabilityUpdateRequest,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AvailabilityResponse:
    previous_availability = current.availability
    availability_changed = (
        payload.availability is not None
        and payload.availability != previous_availability
    )
    if (
        payload.current_timezone is None
        and payload.home_timezone is None
        and payload.availability is None
        and payload.sleep_start_minutes is None
        and payload.sleep_end_minutes is None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail='At least one availability field is required',
        )
    if (payload.sleep_start_minutes is None) != (payload.sleep_end_minutes is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail='Sleep start and wake-up times must be provided together',
        )
    if (
        payload.sleep_start_minutes is not None
        and payload.sleep_start_minutes == payload.sleep_end_minutes
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail='Sleep start and wake-up times must be different',
        )
    if payload.current_timezone is not None:
        current.current_timezone = _validate_timezone(payload.current_timezone)
    if payload.home_timezone is not None:
        current.home_timezone = _validate_timezone(payload.home_timezone)
    if payload.current_timezone is not None or payload.home_timezone is not None:
        current.timezone_setup_completed = True
    if payload.availability is not None:
        current.availability = payload.availability
    if payload.sleep_start_minutes is not None and payload.sleep_end_minutes is not None:
        current.sleep_start_minutes = payload.sleep_start_minutes
        current.sleep_end_minutes = payload.sleep_end_minutes
    db.add(current)
    db.commit()
    db.refresh(current)
    if availability_changed:
        record_observation(db, current, source='manual')
        db.commit()
        membership = get_current_membership(db, current.id)
        if membership is not None:
            notify_availability_change(db, current, membership.family_id, current.availability.value)
    await broadcast_user_availability(db, current, source='availability')
    return _response(current)
