from __future__ import annotations

import json
import logging
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.models import ChildProfile, ChildReminderDelivery, ChildRoutine, ChildRoutineOccurrence, ChildWeeklyReport, Family, FestivalEventDelivery, NotificationHistory
from app.services.festival_events import INDIA_TIMEZONE, events_on
from app.services.notification_service import family_recipient_ids, notify_users, retry_pending_notifications

logger = logging.getLogger(__name__)


def _family_zone(family: Family) -> ZoneInfo:
    try:
        return ZoneInfo(family.timezone or 'UTC')
    except ZoneInfoNotFoundError:
        logger.error('Invalid timezone for family %s: %s; falling back to UTC', family.id, family.timezone)
        return ZoneInfo('UTC')


def _ensure_day(db: Session, child: ChildProfile, day: date) -> list[ChildRoutineOccurrence]:
    rows = list(db.scalars(select(ChildRoutineOccurrence).where(
        ChildRoutineOccurrence.child_id == child.id,
        ChildRoutineOccurrence.family_id == child.family_id,
        ChildRoutineOccurrence.activity_date == day,
    )).all())
    existing = {row.routine_id for row in rows}
    routines = db.scalars(select(ChildRoutine).where(
        ChildRoutine.child_id == child.id, ChildRoutine.family_id == child.family_id,
        ChildRoutine.is_active.is_(True),
    )).all()
    for routine in routines:
        if routine.weekdays_mask & (1 << day.weekday()) and routine.id not in existing:
            item = ChildRoutineOccurrence(
                child_id=child.id, routine_id=routine.id, family_id=child.family_id,
                activity_date=day, activity_name=routine.activity_name, category=routine.category,
                start_minute=routine.start_minute, end_minute=routine.end_minute,
                description=routine.description,
            )
            try:
                with db.begin_nested():
                    db.add(item)
                    db.flush()
                rows.append(item)
                existing.add(routine.id)
            except IntegrityError:
                pass
    return rows


def _report_snapshot(db: Session, child: ChildProfile, week_start: date) -> dict:
    by_day: list[dict] = []
    all_rows: list[ChildRoutineOccurrence] = []
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        rows = _ensure_day(db, child, day)
        all_rows.extend(rows)
        counts = {'scheduled': len(rows), 'completed': 0, 'partially_completed': 0, 'not_completed': 0, 'not_reported': 0}
        for row in rows:
            field = {'COMPLETED': 'completed', 'PARTIALLY_COMPLETED': 'partially_completed', 'NOT_COMPLETED': 'not_completed'}.get(row.status, 'not_reported')
            counts[field] += 1
        by_day.append({'date': day.isoformat(), **counts})
    total = len(all_rows)
    completed = sum(row.status == 'COMPLETED' for row in all_rows)
    partial = sum(row.status == 'PARTIALLY_COMPLETED' for row in all_rows)
    not_completed = sum(row.status == 'NOT_COMPLETED' for row in all_rows)
    reported = completed + partial + not_completed
    by_activity: dict[tuple[str, str], dict] = {}
    for row in all_rows:
        item = by_activity.setdefault((row.activity_name, row.category), {
            'activity_name': row.activity_name, 'category': row.category, 'weekly_target': 0,
            'completed': 0, 'partially_completed': 0, 'not_completed': 0, 'not_reported': 0,
        })
        item['weekly_target'] += 1
        item[{'COMPLETED': 'completed', 'PARTIALLY_COMPLETED': 'partially_completed', 'NOT_COMPLETED': 'not_completed'}.get(row.status, 'not_reported')] += 1
    return {
        'child_id': child.id, 'child_name': child.name,
        'week_start': week_start.isoformat(), 'week_end': (week_start + timedelta(days=6)).isoformat(),
        'total_scheduled': total, 'completed': completed, 'partially_completed': partial,
        'not_completed': not_completed, 'not_reported': total - reported,
        'completion_percent': round(completed / reported * 100, 1) if reported else None,
        'reporting_coverage_percent': round(reported / total * 100, 1) if total else None,
        'days': by_day, 'activities': list(by_activity.values()),
    }


def _save_week(db: Session, child: ChildProfile, week_start: date, generated_at: datetime) -> bool:
    existing = db.scalar(select(ChildWeeklyReport.id).where(
        ChildWeeklyReport.child_id == child.id, ChildWeeklyReport.week_start == week_start,
    ))
    if existing is not None:
        return False
    snapshot = _report_snapshot(db, child, week_start)
    row = ChildWeeklyReport(
        child_id=child.id, family_id=child.family_id, week_start=week_start,
        week_end=week_start + timedelta(days=6), total_scheduled=snapshot['total_scheduled'],
        completed=snapshot['completed'], partially_completed=snapshot['partially_completed'],
        not_completed=snapshot['not_completed'], not_reported=snapshot['not_reported'],
        completion_percent=snapshot['completion_percent'],
        reporting_coverage_percent=snapshot['reporting_coverage_percent'],
        generated_at=generated_at, data_snapshot=json.dumps(snapshot, separators=(',', ':')),
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def _last_completed_week_end(local_now: datetime) -> date:
    # Reports become due at Saturday 23:55 local time; on later days, recover the latest Saturday.
    days_since_saturday = (local_now.date().weekday() - 5) % 7
    end = local_now.date() - timedelta(days=days_since_saturday)
    if local_now.date() == end and local_now.time() < time(23, 55):
        end -= timedelta(days=7)
    return end


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _festival_retry_delay(attempts: int) -> timedelta:
    seconds = (60, 300, 900, 3600, 21600)[min(max(attempts - 1, 0), 4)]
    return timedelta(seconds=seconds)


def _claim_festival_delivery(db: Session, family_id: int, user_id: int, event_key: str, event_day: date, now: datetime) -> int | None:
    filters = (
        FestivalEventDelivery.user_id == user_id,
        FestivalEventDelivery.event_key == event_key,
        FestivalEventDelivery.event_date == event_day,
    )
    delivery = db.scalar(select(FestivalEventDelivery).where(*filters).with_for_update())
    if delivery is None:
        try:
            with db.begin_nested():
                delivery = FestivalEventDelivery(
                    family_id=family_id, user_id=user_id, event_key=event_key,
                    event_date=event_day, status='pending',
                )
                db.add(delivery)
                db.flush()
            db.commit()
        except IntegrityError:
            # A different scheduler process inserted the same logical claim.
            pass
        delivery = db.scalar(select(FestivalEventDelivery).where(*filters).with_for_update())
    if delivery is None or delivery.status == 'delivered':
        return None
    if delivery.status == 'sending':
        claimed_at = _as_utc(delivery.claimed_at)
        if claimed_at is not None and now - claimed_at < timedelta(minutes=15):
            return None
    else:
        next_attempt = _as_utc(delivery.next_attempt_at)
        if next_attempt is not None and next_attempt > now:
            return None
    delivery.status = 'sending'
    delivery.claimed_at = now
    delivery.next_attempt_at = None
    delivery.attempts += 1
    db.commit()
    return delivery.id


def _send_festival_event(db: Session, family: Family, event, now: datetime) -> int:
    event_id = f'{event.key}:{event.day.isoformat()}'
    attempts = 0
    for recipient_id in family_recipient_ids(db, family.id):
        delivery_id = _claim_festival_delivery(db, family.id, recipient_id, event.key, event.day, now)
        if delivery_id is None:
            continue
        attempts += 1
        try:
            notify_users(
                db,
                recipient_ids=[recipient_id],
                family_id=family.id,
                category='family_membership_updates',
                event_type='indian_festival_greeting',
                title=f'Happy {event.name}!',
                body=event.greeting,
                entity_id=event_id,
                deep_link=f'synchronicity://family/{family.id}/notifications',
                bypass_preferences=True,
                reuse_failed_history=True,
                exact_entity_match=True,
            )
            history = db.scalar(select(NotificationHistory).where(
                NotificationHistory.user_id == recipient_id,
                NotificationHistory.event_type == 'indian_festival_greeting',
                NotificationHistory.entity_id == event_id,
            ).order_by(NotificationHistory.id.desc()))
            delivery = db.get(FestivalEventDelivery, delivery_id)
            if delivery is not None:
                delivery.claimed_at = None
                if history is not None and history.delivered:
                    delivery.status = 'delivered'
                    delivery.delivered_at = now
                    delivery.next_attempt_at = None
                else:
                    delivery.status = 'retry'
                    delivery.next_attempt_at = now + _festival_retry_delay(delivery.attempts)
                db.commit()
        except Exception:
            logger.exception('Festival notification attempt failed: family_id=%s event=%s recipient_id=%s', family.id, event_id, recipient_id)
            db.rollback()
            try:
                delivery = db.get(FestivalEventDelivery, delivery_id)
                if delivery is not None:
                    delivery.status = 'retry'
                    delivery.claimed_at = None
                    delivery.next_attempt_at = now + _festival_retry_delay(delivery.attempts)
                    db.commit()
            except Exception:
                db.rollback()
                logger.exception('Unable to persist festival notification retry state: delivery_id=%s', delivery_id)
    return attempts


def process_due_jobs(now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    stats = {'reports': 0, 'reminders': 0, 'festivals': 0}
    with SessionLocal() as db:
        retry_pending_notifications(db)
        families = list(db.scalars(select(Family)).all())
        for family in families:
            local_now = now.astimezone(_family_zone(family))
            # Send each day's reminder at/after 22:00, including safe recovery after downtime.
            if local_now.time() >= time(22, 0):
                delivery = ChildReminderDelivery(family_id=family.id, reminder_date=local_now.date())
                try:
                    with db.begin_nested():
                        db.add(delivery)
                        db.flush()
                    recipient_ids = family_recipient_ids(db, family.id)
                    notify_users(
                        db, recipient_ids=recipient_ids, family_id=family.id,
                        category='family_membership_updates', event_type='child_daily_routine_reminder',
                        title="Daily Children's Routine Update",
                        body="Please update today's activity statuses.",
                        entity_id=f'{family.id}:{local_now.date().isoformat()}',
                        deep_link=f'synchronicity://family/{family.id}/children',
                    )
                    stats['reminders'] += 1
                except IntegrityError:
                    db.rollback()

            # Festivals use the Indian date, not the host, member, or family timezone.
            # The scheduler sends at/after 09:00 IST and checks yesterday as a one-day
            # recovery window after a restart or a missed tick.
            india_now = now.astimezone(INDIA_TIMEZONE)
            india_day = india_now.date()
            for event_day in (india_day - timedelta(days=1), india_day):
                if event_day == india_day and india_now.time() < time(9, 0):
                    continue
                for event in events_on(event_day):
                    if _send_festival_event(db, family, event, now):
                        stats['festivals'] += 1

            due_end = _last_completed_week_end(local_now)
            first_day = db.scalar(select(ChildRoutineOccurrence.activity_date).where(
                ChildRoutineOccurrence.family_id == family.id,
            ).order_by(ChildRoutineOccurrence.activity_date).limit(1))
            first_routine = db.scalar(select(ChildRoutine.created_at).where(ChildRoutine.family_id == family.id).order_by(ChildRoutine.created_at).limit(1))
            if first_day:
                first_monday = first_day - timedelta(days=(first_day.weekday() + 1) % 7)
            elif first_routine:
                first_date = first_routine.date()
                first_monday = first_date - timedelta(days=(first_date.weekday() + 1) % 7)
            else:
                continue
            target_monday = due_end - timedelta(days=6)
            week = first_monday
            children = list(db.scalars(select(ChildProfile).where(ChildProfile.family_id == family.id)).all())
            while week <= target_monday:
                if week + timedelta(days=6) <= due_end:
                    for child in children:
                        if _save_week(db, child, week, now):
                            stats['reports'] += 1
                week += timedelta(days=7)
    return stats


def scheduler_loop(stop_event) -> None:
    import time as time_module
    while not stop_event.wait(30):
        try:
            counts = process_due_jobs()
            if counts['reports'] or counts['reminders']:
                logger.info('Child routine scheduled work: %s', counts)
        except Exception:
            logger.exception('Child routine scheduler iteration failed; will retry')
