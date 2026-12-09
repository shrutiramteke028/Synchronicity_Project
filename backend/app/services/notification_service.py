from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import DeviceToken, FamilyMember, NotificationHistory, NotificationPreference, User

logger = logging.getLogger(__name__)


def _safe_firebase_error(exc: Exception) -> tuple[str, str]:
    code = getattr(exc, 'code', None)
    code_text = getattr(code, 'value', code) or type(exc).__name__
    detail = str(exc).replace('\n', ' ')
    detail = re.sub(r'(?i)(token|registration[_ -]?token|key)[=: ]+[A-Za-z0-9_.:-]{16,}', r'\1=<redacted>', detail)
    # Never emit long opaque token/key-like values into application logs.
    if len(detail) > 240:
        detail = detail[:240] + '…'
    return str(code_text), detail

try:
    import firebase_admin
    from firebase_admin import credentials, messaging
except ImportError:  # pragma: no cover - optional until dependencies are installed
    firebase_admin = None
    credentials = None
    messaging = None


DEFAULT_PREFERENCES = {
    'availability_updates': True,
    'emergency_busy_alerts': True,
    'family_invitations': True,
    'family_membership_updates': True,
    'ai_prediction_suggestions': False,
    'location_sharing_updates': True,
}


class InvalidDeviceToken(Exception):
    pass


def _firebase_app():
    if firebase_admin is None:
        return None
    if firebase_admin._apps:
        app = firebase_admin.get_app()
        expected = get_settings().firebase_project_id
        actual = getattr(app, 'project_id', None)
        if expected and actual and actual != expected:
            logger.error('Firebase project mismatch: expected=%s actual=%s', expected, actual)
            return None
        return app
    path = get_settings().firebase_service_account_path
    if not path or not Path(path).is_file():
        return None
    try:
        app = firebase_admin.initialize_app(credentials.Certificate(path))
        expected = get_settings().firebase_project_id
        actual = getattr(app, 'project_id', None)
        if expected and actual and actual != expected:
            logger.error('Firebase project mismatch: expected=%s actual=%s', expected, actual)
            firebase_admin.delete_app(app)
            return None
        logger.info('Firebase Admin initialized: project=%s', actual or expected)
        return app
    except Exception as exc:  # credentials must never prevent the API from starting
        code, detail = _safe_firebase_error(exc)
        logger.warning('Firebase initialization unavailable: code=%s detail=%s', code, detail)
        return None


def get_or_create_preferences(db: Session, user_id: int) -> NotificationPreference:
    preferences = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user_id))
    if preferences is None:
        preferences = NotificationPreference(user_id=user_id, **DEFAULT_PREFERENCES)
        db.add(preferences)
        db.flush()
    return preferences


def preference_enabled(db: Session, user_id: int, category: str) -> bool:
    preferences = get_or_create_preferences(db, user_id)
    return bool(getattr(preferences, category, False))


def register_device(db: Session, user: User, device_token: str, platform: str) -> None:
    existing = db.scalar(select(DeviceToken).where(DeviceToken.device_token == device_token))
    now = datetime.now(timezone.utc)
    if existing is None:
        existing = DeviceToken(user_id=user.id, device_token=device_token, device_platform=platform)
        db.add(existing)
    else:
        existing.user_id = user.id
        existing.device_platform = platform
        existing.is_active = True
        existing.updated_at = now
    existing.last_used_at = now
    db.commit()


def unregister_device(db: Session, user: User, device_token: str) -> bool:
    device = db.scalar(select(DeviceToken).where(DeviceToken.user_id == user.id, DeviceToken.device_token == device_token))
    if device is None:
        return False
    db.delete(device)
    db.commit()
    return True


def _send_token(token: str, title: str, body: str, data: dict[str, str]) -> bool:
    app = _firebase_app()
    if app is None or messaging is None:
        return False
    try:
        message = messaging.Message(notification=messaging.Notification(title=title, body=body), data=data, webpush=messaging.WebpushConfig(notification=messaging.WebpushNotification(title=title, body=body)), token=token)
        message_id = messaging.send(message, app=app)
        logger.info('FCM send accepted: message_id=%s', message_id)
        return True
    except Exception as exc:
        code, detail = _safe_firebase_error(exc)
        logger.error('Firebase delivery failed: code=%s detail=%s', code, detail)
        if type(exc).__name__ in {'UnregisteredError', 'InvalidArgumentError'} or code in {'UNREGISTERED', 'INVALID_ARGUMENT', 'registration-token-not-registered', 'invalid-argument'}:
            raise InvalidDeviceToken from exc
        return False


def notify_users(
    db: Session,
    *,
    recipient_ids: list[int],
    family_id: int | None,
    category: str,
    event_type: str,
    title: str,
    body: str,
    entity_id: str | None = None,
    deep_link: str | None = None,
    exclude_user_id: int | None = None,
    bypass_preferences: bool = False,
    reuse_failed_history: bool = False,
    exact_entity_match: bool = False,
) -> int:
    delivered_count = 0
    logger.info('Notification event triggered: event_type=%s family_id=%s recipients=%s', event_type, family_id, len(set(recipient_ids)))
    for recipient_id in set(recipient_ids):
        if exclude_user_id == recipient_id:
            continue
        if not bypass_preferences and not preference_enabled(db, recipient_id, category):
            continue
        history_query = select(NotificationHistory).where(
            NotificationHistory.user_id == recipient_id,
            NotificationHistory.event_type == event_type,
        )
        if entity_id and exact_entity_match:
            history_query = history_query.where(NotificationHistory.entity_id == entity_id)
        latest = db.scalar(history_query.order_by(NotificationHistory.id.desc())) if entity_id else None
        same_logical_event = latest is not None and latest.entity_id == entity_id
        if same_logical_event and latest.delivered:
            logger.info('Notification duplicate suppressed: event_type=%s recipient_id=%s', event_type, recipient_id)
            continue
        if same_logical_event and reuse_failed_history:
            history = latest
        else:
            history = NotificationHistory(
                user_id=recipient_id,
                family_id=family_id,
                event_type=event_type,
                category=category,
                entity_id=entity_id,
                deep_link=deep_link,
                title=title,
                body=body,
                delivered=False,
            )
            db.add(history)
            db.flush()
        devices = list(db.scalars(select(DeviceToken).where(DeviceToken.user_id == recipient_id, DeviceToken.is_active.is_(True))).all())
        logger.info('Notification recipient selected: recipient_id=%s active_devices=%s', recipient_id, len(devices))
        recipient_delivered = False
        for device in devices:
            try:
                success = _send_token(device.device_token, title, body, {
                    'event_type': event_type,
                    'category': category,
                    'deep_link': deep_link or '',
                    'entity_id': entity_id or '',
                })
            except InvalidDeviceToken:
                device.is_active = False
                success = False
            if success:
                history.delivered = True
                recipient_delivered = True
                delivered_count += 1
        if not recipient_delivered:
            logger.warning(
                'Notification not delivered: event_type=%s recipient_id=%s active_devices=%s',
                event_type, recipient_id, len(devices),
            )
    db.commit()
    logger.info('Notification history recorded: event_type=%s delivered_devices=%s', event_type, delivered_count)
    return delivered_count


def family_recipient_ids(db: Session, family_id: int) -> list[int]:
    return list(db.scalars(select(FamilyMember.user_id).where(FamilyMember.family_id == family_id)).all())


def notify_availability_change(db: Session, user: User, family_id: int, status: str) -> int:
    return notify_users(
        db, recipient_ids=family_recipient_ids(db, family_id), family_id=family_id,
        category='availability_updates', event_type='availability_changed',
        title='Family availability updated', body=f'{user.name} is now {status.lower()}.',
        entity_id=f'{user.id}:{status}', deep_link=f'synchronicity://family/{family_id}/availability',
        exclude_user_id=user.id,
    )


def notify_emergency_change(db: Session, user: User, family_id: int, active: bool) -> int:
    return notify_users(
        db, recipient_ids=family_recipient_ids(db, family_id), family_id=family_id,
        category='emergency_busy_alerts', event_type='emergency_busy_changed',
        title='Emergency Busy updated', body=f'{user.name} has {"activated" if active else "cleared"} Emergency Busy.',
        entity_id=f'{user.id}:{int(active)}', deep_link=f'synchronicity://family/{family_id}/availability',
        exclude_user_id=user.id,
    )


def retry_pending_notifications(db: Session, *, limit: int = 100) -> int:
    """Retry recorded push failures in place so a retry does not create another logical notification."""
    rows = db.scalars(
        select(NotificationHistory)
        .where(
            NotificationHistory.delivered.is_(False),
            NotificationHistory.event_type.in_([
                'child_incident_reported',
                'child_daily_routine_reminder',
            ]),
        )
        .order_by(NotificationHistory.created_at, NotificationHistory.id)
        .limit(limit)
    ).all()
    newly_delivered = 0
    for history in rows:
        devices = list(db.scalars(select(DeviceToken).where(
            DeviceToken.user_id == history.user_id,
            DeviceToken.is_active.is_(True),
        )).all())
        if not devices:
            continue
        for device in devices:
            try:
                sent = _send_token(device.device_token, history.title, history.body, {
                    'event_type': history.event_type,
                    'category': history.category,
                    'deep_link': history.deep_link or '',
                    'entity_id': history.entity_id or '',
                })
            except InvalidDeviceToken:
                device.is_active = False
                sent = False
            if sent:
                history.delivered = True
                newly_delivered += 1
                break
    if rows:
        db.commit()
    return newly_delivered
