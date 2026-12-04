from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import get_current_membership, get_current_user
from app.db.database import get_db
from app.models import FamilyMember, GoogleCalendarConnection, User
from app.schemas.calendar import (
    CalendarConnectResponse,
    CommonAvailabilityResponse,
    CalendarStatusResponse,
    EmergencyStatusResponse,
    EmergencyStatusUpdate,
    FreeBusyResponse,
)
from app.services.google_calendar_service import (
    GoogleCalendarAuthorizationError,
    GoogleCalendarConfigurationError,
    authorization_url,
    decode_oauth_state,
    exchange_code,
    fetch_free_busy,
    connection_is_usable,
    persist_connection,
)
from app.services.realtime import broadcast_user_availability
from app.services.availability_prediction import record_observation
from app.services.notification_service import notify_emergency_change

router = APIRouter(prefix='/calendar', tags=['calendar'])


def _merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if not merged or start > merged[-1][1]:
            merged.append((start, end))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
    return merged


def _subtract_busy(
    start: datetime,
    end: datetime,
    busy: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    free = [(start, end)]
    for busy_start, busy_end in _merge_intervals(busy):
        next_free: list[tuple[datetime, datetime]] = []
        for free_start, free_end in free:
            if busy_end <= free_start or busy_start >= free_end:
                next_free.append((free_start, free_end))
                continue
            if free_start < busy_start:
                next_free.append((free_start, busy_start))
            if busy_end < free_end:
                next_free.append((busy_end, free_end))
        free = next_free
    return free


def _configuration_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail='Google Calendar is not configured for this environment.',
    )


@router.get('/status', response_model=CalendarStatusResponse)
def calendar_status(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CalendarStatusResponse:
    connection = db.query(GoogleCalendarConnection).filter(
        GoogleCalendarConnection.user_id == current.id,
    ).one_or_none()
    connected = connection_is_usable(connection)
    return CalendarStatusResponse(
        connected=connected,
        account_identifier=connection.google_account_identifier if connected and connection else None,
    )


@router.post('/connect', response_model=CalendarConnectResponse)
def start_calendar_connect(current: User = Depends(get_current_user)) -> CalendarConnectResponse:
    try:
        return CalendarConnectResponse(authorization_url=authorization_url(current))
    except GoogleCalendarConfigurationError as exc:
        raise _configuration_error() from exc


@router.get('/callback')
def calendar_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Google Calendar authorization was cancelled or denied.',
        )
    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Google authorization response is incomplete.',
        )
    try:
        user_id = decode_oauth_state(state)
        if db.get(User, user_id) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='The Synchronicity user for this authorization no longer exists.',
            )
        token_data = exchange_code(code)
        persist_connection(
            db,
            user_id,
            token_data['refresh_token'],
            account_identifier=token_data.get('account_identifier') or token_data.get('email'),
        )
    except HTTPException:
        raise
    except GoogleCalendarConfigurationError as exc:
        raise _configuration_error() from exc
    except GoogleCalendarAuthorizationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    success_uri = get_settings().google_success_redirect_uri
    if success_uri:
        return RedirectResponse(url=success_uri, status_code=status.HTTP_303_SEE_OTHER)
    return HTMLResponse(
        '<h1>Google Calendar connected</h1><p>You can return to Synchronicity.</p>'
    )


@router.post('/disconnect', response_model=CalendarStatusResponse)
def disconnect_calendar(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CalendarStatusResponse:
    connection = db.query(GoogleCalendarConnection).filter(
        GoogleCalendarConnection.user_id == current.id,
    ).one_or_none()
    if connection is not None:
        db.delete(connection)
        db.commit()
    return CalendarStatusResponse(connected=False)


@router.get('/free-busy', response_model=FreeBusyResponse)
def get_free_busy(
    time_min: datetime | None = Query(default=None),
    time_max: datetime | None = Query(default=None),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FreeBusyResponse:
    start = time_min or datetime.now(timezone.utc)
    end = time_max or start + timedelta(days=7)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if end <= start:
        raise HTTPException(status_code=422, detail='time_max must be after time_min')
    connection = db.query(GoogleCalendarConnection).filter(
        GoogleCalendarConnection.user_id == current.id,
    ).one_or_none()
    if not connection_is_usable(connection):
        return FreeBusyResponse(
            connected=False,
            timezone=current.current_timezone,
            time_min=start,
            time_max=end,
            busy_intervals=[],
            unavailable_reason='Google Calendar is not connected; manual availability remains active.',
        )
    try:
        intervals = fetch_free_busy(connection, start, end)
    except GoogleCalendarConfigurationError as exc:
        raise _configuration_error() from exc
    except GoogleCalendarAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return FreeBusyResponse(
        connected=True,
        timezone=current.current_timezone,
        time_min=start,
        time_max=end,
        busy_intervals=intervals,
    )


@router.get('/family-common-availability', response_model=CommonAvailabilityResponse)
def get_family_common_availability(
    time_min: datetime | None = Query(default=None),
    time_max: datetime | None = Query(default=None),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommonAvailabilityResponse:
    start = time_min or datetime.now(timezone.utc)
    end = time_max or start + timedelta(days=7)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if end <= start:
        raise HTTPException(status_code=422, detail='time_max must be after time_min')

    membership = get_current_membership(db, current.id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Family membership is required')

    rows = db.execute(
        select(User, FamilyMember)
        .join(FamilyMember, FamilyMember.user_id == User.id)
        .where(FamilyMember.family_id == membership.family_id)
    ).all()
    busy: list[tuple[datetime, datetime]] = []
    unknown_members: list[str] = []
    for user, _ in rows:
        if user.emergency_busy or user.availability.value == 'BUSY':
            busy.append((start, end))
            continue
        connection = user.google_calendar_connection
        if not connection_is_usable(connection):
            unknown_members.append(user.name)
            continue
        try:
            intervals = fetch_free_busy(connection, start, end)
        except GoogleCalendarAuthorizationError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        busy.extend((item['start'], item['end']) for item in intervals)

    if unknown_members:
        return CommonAvailabilityResponse(
            complete=False,
            time_min=start,
            time_max=end,
            common_free_intervals=[],
            unavailable_reason=(
                'Availability is incomplete because these members have no usable calendar connection: '
                + ', '.join(unknown_members)
            ),
        )

    free = _subtract_busy(start, end, busy)
    return CommonAvailabilityResponse(
        complete=True,
        time_min=start,
        time_max=end,
        common_free_intervals=[{'start': free_start, 'end': free_end} for free_start, free_end in free],
    )


@router.get('/emergency', response_model=EmergencyStatusResponse)
def get_emergency_status(current: User = Depends(get_current_user)) -> EmergencyStatusResponse:
    return EmergencyStatusResponse(emergency_busy=current.emergency_busy)


@router.patch('/emergency', response_model=EmergencyStatusResponse)
async def update_emergency_status(
    payload: EmergencyStatusUpdate,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmergencyStatusResponse:
    emergency_changed = current.emergency_busy != payload.emergency_busy
    current.emergency_busy = payload.emergency_busy
    db.add(current)
    db.commit()
    db.refresh(current)
    if emergency_changed:
        record_observation(
            db,
            current,
            source='emergency',
            status='UNAVAILABLE' if current.emergency_busy else current.availability.value,
        )
        db.commit()
        membership = get_current_membership(db, current.id)
        if membership is not None:
            notify_emergency_change(db, current, membership.family_id, current.emergency_busy)
    await broadcast_user_availability(db, current, source='emergency')
    return EmergencyStatusResponse(emergency_busy=current.emergency_busy)
