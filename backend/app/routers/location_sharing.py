from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import get_current_membership, get_current_user
from app.db.database import get_db
from app.models import FamilyMember, LiveLocation, User
from app.schemas.location_sharing import (
    FamilyLocationItem,
    FamilyLocationsResponse,
    LocationShareStatus,
    LocationTimezoneRequest,
    LocationTimezoneResponse,
    LocationUpdateRequest,
)
from app.services.notification_service import family_recipient_ids, notify_users
from app.services.realtime import family_connections
from app.services.timezone_lookup import timezone_for_coordinates

router = APIRouter(prefix='/location-sharing', tags=['location-sharing'])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _membership(current: User, db: Session) -> FamilyMember:
    membership = get_current_membership(db, current.id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Approved family membership is required',
        )
    return membership


def _row(db: Session, user_id: int) -> LiveLocation | None:
    return db.scalar(select(LiveLocation).where(LiveLocation.user_id == user_id))


def _status(location: LiveLocation | None) -> LocationShareStatus:
    if location is None or not location.is_sharing:
        return LocationShareStatus(is_sharing=False)
    fresh = _fresh(location, _now())
    return LocationShareStatus(
        is_sharing=True,
        last_updated=location.last_updated,
        latitude=location.latitude if fresh else None,
        longitude=location.longitude if fresh else None,
    )


def _fresh(location: LiveLocation, now: datetime) -> bool:
    if location.last_updated is None:
        return False
    age = (now - (_utc(location.last_updated) or now)).total_seconds()
    return age <= max(30, get_settings().location_stale_after_seconds)


def _family_locations(db: Session, family_id: int) -> list[FamilyLocationItem]:
    now = _now()
    rows = db.execute(
        select(LiveLocation, User)
        .join(User, User.id == LiveLocation.user_id)
        .where(
            LiveLocation.family_id == family_id,
            LiveLocation.is_sharing.is_(True),
        )
        .order_by(User.name)
    ).all()
    items: list[FamilyLocationItem] = []
    for location, user in rows:
        fresh = _fresh(location, now)
        items.append(
            FamilyLocationItem(
                user_id=user.id,
                name=user.name,
                latitude=location.latitude if fresh and location.latitude is not None else None,
                longitude=location.longitude if fresh and location.longitude is not None else None,
                last_updated=location.last_updated or location.created_at,
                is_stale=not fresh,
            )
        )
    return items


async def _broadcast(family_id: int, event: dict) -> None:
    await family_connections.broadcast(family_id, event)


@router.post('/start', response_model=LocationShareStatus)
async def start_location_sharing(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LocationShareStatus:
    membership = _membership(current, db)
    location = _row(db, current.id)
    was_sharing = bool(location and location.is_sharing)
    if location is None:
        location = LiveLocation(user_id=current.id, family_id=membership.family_id, is_sharing=True)
        db.add(location)
    else:
        location.family_id = membership.family_id
        location.is_sharing = True
    db.commit()
    db.refresh(location)
    if not was_sharing:
        await _broadcast(
            membership.family_id,
            {'type': 'location.sharing_started', 'member': {'user_id': current.id, 'name': current.name}},
        )
        notify_users(
            db,
            recipient_ids=family_recipient_ids(db, membership.family_id),
            family_id=membership.family_id,
            category='location_sharing_updates',
            event_type='location_sharing_started',
            title='Family location sharing started',
            body=f'{current.name} started sharing their location.',
            entity_id=str(current.id),
            deep_link=f'synchronicity://family/{membership.family_id}/location',
            exclude_user_id=current.id,
        )
    return _status(location)


@router.post('/stop', response_model=LocationShareStatus)
async def stop_location_sharing(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LocationShareStatus:
    membership = _membership(current, db)
    location = _row(db, current.id)
    was_sharing = bool(location and location.is_sharing)
    if location is not None:
        location.is_sharing = False
        # Clear coordinates immediately so a stopped share cannot leak its last point.
        location.latitude = None
        location.longitude = None
        location.last_updated = None
        db.add(location)
        db.commit()
    if was_sharing:
        await _broadcast(
            membership.family_id,
            {'type': 'location.sharing_stopped', 'member': {'user_id': current.id, 'name': current.name}},
        )
        notify_users(
            db,
            recipient_ids=family_recipient_ids(db, membership.family_id),
            family_id=membership.family_id,
            category='location_sharing_updates',
            event_type='location_sharing_stopped',
            title='Family location sharing stopped',
            body=f'{current.name} stopped sharing their location.',
            entity_id=str(current.id),
            deep_link=f'synchronicity://family/{membership.family_id}/location',
            exclude_user_id=current.id,
        )
    return LocationShareStatus(is_sharing=False)


@router.post('/update', response_model=LocationShareStatus)
async def update_location(
    payload: LocationUpdateRequest,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LocationShareStatus:
    membership = _membership(current, db)
    location = _row(db, current.id)
    if location is None or not location.is_sharing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Start location sharing before sending a location update',
        )
    now = _now()
    location.family_id = membership.family_id
    location.latitude = payload.latitude
    location.longitude = payload.longitude
    location.last_updated = now
    db.add(location)
    db.commit()
    db.refresh(location)
    await _broadcast(
        membership.family_id,
        {
            'type': 'location.updated',
            'member': {
                'user_id': current.id,
                'name': current.name,
                'latitude': payload.latitude,
                'longitude': payload.longitude,
                'last_updated': now.isoformat(),
            },
        },
    )
    return _status(location)


@router.get('/family', response_model=FamilyLocationsResponse)
def get_family_locations(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyLocationsResponse:
    membership = _membership(current, db)
    return FamilyLocationsResponse(
        locations=_family_locations(db, membership.family_id),
        stale_after_seconds=max(30, get_settings().location_stale_after_seconds),
    )


@router.get('/status', response_model=LocationShareStatus)
def get_location_status(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LocationShareStatus:
    _membership(current, db)
    return _status(_row(db, current.id))


@router.post('/timezone', response_model=LocationTimezoneResponse)
def detect_location_timezone(
    payload: LocationTimezoneRequest,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LocationTimezoneResponse:
    """Resolve a user-provided GPS fix to an IANA timezone.

    This endpoint never changes the saved timezone. The client presents the
    result and explicitly saves it through the existing availability endpoint.
    """
    _membership(current, db)
    detected = timezone_for_coordinates(payload.latitude, payload.longitude)
    if not detected:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail='No IANA timezone could be determined for this location',
        )
    now = datetime.now(timezone.utc).astimezone(ZoneInfo(detected))
    return LocationTimezoneResponse(
        timezone=detected,
        local_time=now,
        changed=detected != current.current_timezone,
    )
