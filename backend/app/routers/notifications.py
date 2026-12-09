from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models import DeviceToken, NotificationHistory, NotificationPreference, User
from app.schemas.notifications import (
    DeviceRegistrationRequest,
    DeviceRegistrationResponse,
    DeviceUnregistrationRequest,
    NotificationHistoryItem,
    NotificationPreferencesResponse,
    NotificationPreferencesUpdate,
)
from app.services.notification_service import get_or_create_preferences, register_device, unregister_device

router = APIRouter(prefix='/notifications', tags=['notifications'])


def _preference_response(row: NotificationPreference) -> NotificationPreferencesResponse:
    return NotificationPreferencesResponse(
        availability_updates=row.availability_updates,
        emergency_busy_alerts=row.emergency_busy_alerts,
        family_invitations=row.family_invitations,
        family_membership_updates=row.family_membership_updates,
        ai_prediction_suggestions=row.ai_prediction_suggestions,
        location_sharing_updates=row.location_sharing_updates,
    )


@router.post('/register-device', response_model=DeviceRegistrationResponse)
def register_notification_device(payload: DeviceRegistrationRequest, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> DeviceRegistrationResponse:
    existing = db.scalar(select(DeviceToken).where(DeviceToken.device_token == payload.device_token))
    if existing is not None and existing.user_id != current.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail='This device token is already registered to another account')
    register_device(db, current, payload.device_token, payload.device_platform)
    return DeviceRegistrationResponse(registered=True, device_platform=payload.device_platform)


@router.delete('/unregister-device', response_model=DeviceRegistrationResponse)
def unregister_notification_device(payload: DeviceUnregistrationRequest, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> DeviceRegistrationResponse:
    unregister_device(db, current, payload.device_token)
    return DeviceRegistrationResponse(registered=False, device_platform='unknown')


@router.get('/preferences', response_model=NotificationPreferencesResponse)
def get_notification_preferences(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> NotificationPreferencesResponse:
    row = get_or_create_preferences(db, current.id)
    db.commit()
    return _preference_response(row)


@router.patch('/preferences', response_model=NotificationPreferencesResponse)
def update_notification_preferences(payload: NotificationPreferencesUpdate, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> NotificationPreferencesResponse:
    row = get_or_create_preferences(db, current.id)
    for key, value in payload.model_dump(exclude_none=True).items():
        setattr(row, key, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _preference_response(row)


@router.get('/history', response_model=None)
def get_notification_history(format: str | None = Query(default=None), current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[NotificationHistoryItem] | dict[str, list[NotificationHistoryItem]]:
    rows = db.scalars(select(NotificationHistory).where(NotificationHistory.user_id == current.id).order_by(NotificationHistory.created_at.desc()).limit(100)).all()
    items = [NotificationHistoryItem.model_validate(row) for row in rows]
    return {'items': items} if format == 'object' else items


@router.post('/history/{notification_id}/read', response_model=NotificationHistoryItem)
def mark_notification_read(notification_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> NotificationHistoryItem:
    row = db.scalar(
        select(NotificationHistory).where(
            NotificationHistory.id == notification_id,
            NotificationHistory.user_id == current.id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Notification not found')
    row.is_read = True
    db.add(row)
    db.commit()
    db.refresh(row)
    return NotificationHistoryItem.model_validate(row)
