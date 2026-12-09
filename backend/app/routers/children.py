from datetime import date, datetime, timedelta, timezone
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_membership, get_current_user
from app.db.database import get_db
from app.models import ChildIncident, ChildProfile, ChildRoutine, ChildRoutineOccurrence, ChildWeeklyReport, ChildRoutineScheduleOverride, FamilyMember, User
from app.schemas.children import ChildCreate, ChildUpdate, DailyStatusBatch, IncidentCreate, OccurrenceScheduleUpdate, RoutineCreate, RoutineUpdate
from app.services.notification_service import family_recipient_ids, notify_users

router = APIRouter(prefix='/children', tags=['children'])
VALID_STATUSES = {'COMPLETED', 'PARTIALLY_COMPLETED', 'NOT_COMPLETED'}


def _membership(db: Session, user: User) -> FamilyMember:
    member = get_current_membership(db, user.id)
    if member is None:
        raise HTTPException(status_code=403, detail='Approved family membership is required')
    return member


def _child(db: Session, child_id: int, member: FamilyMember) -> ChildProfile:
    child = db.get(ChildProfile, child_id)
    if child is None or child.family_id != member.family_id:
        raise HTTPException(status_code=404, detail='Child profile not found')
    return child


def _weekdays(mask: int) -> list[int]:
    return [day for day in range(7) if mask & (1 << day)]


def _child_json(child: ChildProfile) -> dict:
    return {'id': child.id, 'family_id': child.family_id, 'name': child.name, 'date_of_birth': child.date_of_birth,
            'photo_url': child.photo_url, 'additional_info': child.additional_info, 'created_at': child.created_at}


def _routine_json(routine: ChildRoutine) -> dict:
    return {'id': routine.id, 'child_id': routine.child_id, 'activity_name': routine.activity_name, 'category': routine.category,
            'start_minute': routine.start_minute, 'end_minute': routine.end_minute, 'weekdays': _weekdays(routine.weekdays_mask),
            'description': routine.description, 'is_active': routine.is_active}


def _occurrence_json(item: ChildRoutineOccurrence, db: Session | None = None) -> dict:
    override = None
    editor = None
    if db is not None:
        override = db.scalar(select(ChildRoutineScheduleOverride).where(
            ChildRoutineScheduleOverride.occurrence_id == item.id,
            ChildRoutineScheduleOverride.child_id == item.child_id,
            ChildRoutineScheduleOverride.family_id == item.family_id,
        ))
        if item.updated_by:
            user = db.get(User, item.updated_by)
            editor = user.name if user else None
    return {
        'id': item.id, 'child_id': item.child_id, 'activity_date': item.activity_date,
        'activity_name': override.activity_name if override else item.activity_name,
        'category': override.category if override else item.category,
        'start_minute': override.start_minute if override else item.start_minute,
        'end_minute': override.end_minute if override else item.end_minute,
        'description': override.description if override else item.description,
        'status': item.status or 'NOT_REPORTED', 'schedule_overridden': override is not None or item.schedule_overridden,
        'updated_by': item.updated_by, 'updated_by_name': editor, 'updated_at': item.updated_at,
    }


def _incident_json(item: ChildIncident) -> dict:
    return {'id': item.id, 'child_id': item.child_id, 'category': item.category, 'description': item.description,
            'reported_by': item.reported_by, 'created_at': item.created_at}


def _mask(days: list[int]) -> int:
    return sum(1 << day for day in days)


def _ensure_occurrences(db: Session, child: ChildProfile, day: date) -> list[ChildRoutineOccurrence]:
    routines = db.scalars(select(ChildRoutine).where(ChildRoutine.child_id == child.id, ChildRoutine.is_active.is_(True))).all()
    rows = list(db.scalars(select(ChildRoutineOccurrence).where(
        ChildRoutineOccurrence.child_id == child.id, ChildRoutineOccurrence.activity_date == day,
    )).all())
    existing = {row.routine_id for row in rows}
    for routine in routines:
        if routine.weekdays_mask & (1 << day.weekday()) and routine.id not in existing:
            row = ChildRoutineOccurrence(child_id=child.id, routine_id=routine.id, family_id=child.family_id,
                activity_date=day, activity_name=routine.activity_name, category=routine.category,
                start_minute=routine.start_minute, end_minute=routine.end_minute, description=routine.description)
            try:
                with db.begin_nested():
                    db.add(row)
                    db.flush()
                rows.append(row)
                existing.add(routine.id)
            except IntegrityError:
                pass
    db.commit()
    return sorted(rows, key=lambda item: (item.start_minute, item.id))


def _parse_day(value: date) -> date:
    return value


@router.get('')
def list_children(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    children = db.scalars(select(ChildProfile).where(ChildProfile.family_id == member.family_id).order_by(ChildProfile.name)).all()
    return {'children': [_child_json(child) for child in children]}


@router.post('', status_code=status.HTTP_201_CREATED)
def create_child(payload: ChildCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = ChildProfile(family_id=member.family_id, created_by=current.id, **payload.model_dump())
    db.add(child)
    db.commit()
    db.refresh(child)
    return _child_json(child)


@router.get('/weekly-reports')
def weekly_report_history(child_id: int | None = None, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    query = select(ChildWeeklyReport).where(ChildWeeklyReport.family_id == member.family_id)
    if child_id is not None:
        _child(db, child_id, member)
        query = query.where(ChildWeeklyReport.child_id == child_id)
    reports = db.scalars(query.order_by(ChildWeeklyReport.week_start.desc(), ChildWeeklyReport.child_id)).all()
    return {'reports': [{
        'id': item.id, 'child_id': item.child_id, 'family_id': item.family_id,
        'week_start': item.week_start, 'week_end': item.week_end,
        'total_scheduled': item.total_scheduled, 'completed': item.completed,
        'partially_completed': item.partially_completed, 'not_completed': item.not_completed,
        'not_reported': item.not_reported, 'completion_percent': item.completion_percent,
        'reporting_coverage_percent': item.reporting_coverage_percent,
        'generated_at': item.generated_at, 'snapshot': json.loads(item.data_snapshot),
    } for item in reports]}


@router.get('/incidents')
def list_incidents(child_id: int | None = None, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    query = select(ChildIncident).where(ChildIncident.family_id == member.family_id).order_by(ChildIncident.created_at.desc())
    if child_id is not None:
        _child(db, child_id, member)
        query = query.where(ChildIncident.child_id == child_id)
    rows = db.scalars(query).all()
    result = []
    for item in rows:
        child = db.get(ChildProfile, item.child_id)
        reporter = db.get(User, item.reported_by)
        result.append({**_incident_json(item), 'child_name': child.name if child else None, 'reporter_name': reporter.name if reporter else None})
    return {'incidents': result}


@router.get('/{child_id}')
def get_child(child_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    return _child_json(_child(db, child_id, member))


@router.patch('/{child_id}')
def update_child(child_id: int, payload: ChildUpdate, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(child, key, value)
    db.commit()
    db.refresh(child)
    return _child_json(child)


@router.delete('/{child_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_child(child_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    has_history = db.scalar(select(ChildRoutineOccurrence.id).where(ChildRoutineOccurrence.child_id == child.id).limit(1))
    has_incidents = db.scalar(select(ChildIncident.id).where(ChildIncident.child_id == child.id).limit(1))
    if has_history or has_incidents:
        raise HTTPException(status_code=409, detail='This child has routine or incident history; archive/delete is blocked to preserve records')
    db.query(ChildRoutine).filter(ChildRoutine.child_id == child.id).delete(synchronize_session=False)
    db.delete(child)
    db.commit()


@router.get('/{child_id}/routines')
def list_routines(child_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    rows = db.scalars(select(ChildRoutine).where(ChildRoutine.child_id == child.id).order_by(ChildRoutine.start_minute)).all()
    return {'routines': [_routine_json(row) for row in rows]}


@router.post('/{child_id}/routines', status_code=status.HTTP_201_CREATED)
def create_routine(child_id: int, payload: RoutineCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    values = payload.model_dump(exclude={'weekdays', 'duration_minutes'})
    if payload.duration_minutes is not None:
        values['end_minute'] = payload.start_minute + payload.duration_minutes
    routine = ChildRoutine(child_id=child.id, family_id=member.family_id, weekdays_mask=_mask(payload.weekdays), **values)
    db.add(routine)
    db.commit()
    db.refresh(routine)
    return _routine_json(routine)


@router.patch('/{child_id}/routines/{routine_id}')
def update_routine(child_id: int, routine_id: int, payload: RoutineUpdate, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    routine = db.get(ChildRoutine, routine_id)
    if routine is None or routine.child_id != child.id or routine.family_id != member.family_id:
        raise HTTPException(status_code=404, detail='Routine not found')
    values = payload.model_dump(exclude_unset=True)
    if 'weekdays' in values:
        routine.weekdays_mask = _mask(values.pop('weekdays'))
    duration = values.pop('duration_minutes', None)
    if duration is not None:
        values['end_minute'] = values.get('start_minute', routine.start_minute) + duration
    for key, value in values.items():
        setattr(routine, key, value)
    if routine.end_minute is not None and routine.end_minute <= routine.start_minute:
        raise HTTPException(status_code=422, detail='End time must be after start time')
    if routine.end_minute is not None and routine.end_minute > 1440:
        raise HTTPException(status_code=422, detail='End time must be within the selected day')
    db.commit()
    db.refresh(routine)
    return _routine_json(routine)


@router.delete('/{child_id}/routines/{routine_id}')
def delete_routine(child_id: int, routine_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, bool]:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    routine = db.get(ChildRoutine, routine_id)
    if routine is None or routine.child_id != child.id or routine.family_id != member.family_id:
        raise HTTPException(status_code=404, detail='Routine not found')
    routine.is_active = False
    db.commit()
    return {'deleted': True}


@router.get('/{child_id}/daily')
def daily_schedule(child_id: int, activity_date: date | None = None, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    selected_day = activity_date or date.today()
    items = _ensure_occurrences(db, child, _parse_day(selected_day))
    return {'child': _child_json(child), 'activity_date': selected_day, 'occurrences': [_occurrence_json(row, db) for row in items]}


@router.patch('/{child_id}/daily/{occurrence_id}/schedule')
def override_daily_schedule(child_id: int, occurrence_id: int, payload: OccurrenceScheduleUpdate, activity_date: date = Query(...), current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    row = db.get(ChildRoutineOccurrence, occurrence_id)
    if row is None or row.child_id != child.id or row.family_id != member.family_id or row.activity_date != activity_date:
        raise HTTPException(status_code=404, detail='Scheduled activity not found for this date')
    values = payload.model_dump(exclude_unset=True)
    existing = db.scalar(select(ChildRoutineScheduleOverride).where(
        ChildRoutineScheduleOverride.occurrence_id == row.id,
        ChildRoutineScheduleOverride.family_id == member.family_id,
    ))
    effective = {
        'activity_name': existing.activity_name if existing else row.activity_name,
        'category': existing.category if existing else row.category,
        'start_minute': existing.start_minute if existing else row.start_minute,
        'end_minute': existing.end_minute if existing else row.end_minute,
        'description': existing.description if existing else row.description,
    }
    effective.update(values)
    if effective['end_minute'] is not None and effective['end_minute'] <= effective['start_minute']:
        raise HTTPException(status_code=422, detail='End time must be after start time')
    if effective['start_minute'] < 0 or effective['start_minute'] >= 1440:
        raise HTTPException(status_code=422, detail='Start time must be within the selected day')
    if existing is None:
        existing = ChildRoutineScheduleOverride(occurrence_id=row.id, child_id=child.id, family_id=member.family_id, **effective)
        db.add(existing)
    else:
        for key, value in effective.items():
            setattr(existing, key, value)
    existing.updated_by = current.id
    existing.updated_at = datetime.now(timezone.utc)
    row.schedule_overridden = True
    db.commit()
    db.refresh(row)
    return _occurrence_json(row, db)


@router.put('/{child_id}/daily/{activity_date}/statuses')
def submit_daily_statuses(child_id: int, activity_date: date, payload: DailyStatusBatch, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    rows = _ensure_occurrences(db, child, activity_date)
    by_id = {row.id: row for row in rows}
    for update in payload.updates:
        row = by_id.get(update.occurrence_id)
        if row is None:
            raise HTTPException(status_code=404, detail='One or more activities are not scheduled for this child and date')
        row.status = update.status
        row.updated_by = current.id
        row.updated_at = datetime.now(timezone.utc)
    db.commit()
    refreshed = _ensure_occurrences(db, child, activity_date)
    return {'activity_date': activity_date, 'occurrences': [_occurrence_json(row, db) for row in refreshed]}


@router.get('/{child_id}/weekly-progress')
def weekly_progress(child_id: int, week_start: date | None = None, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    start = week_start or date.today()
    start = start - timedelta(days=(start.weekday() + 1) % 7)
    days = []
    all_rows: list[ChildRoutineOccurrence] = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        rows = _ensure_occurrences(db, child, day)
        all_rows.extend(rows)
        counts = {'scheduled': len(rows), 'completed': 0, 'partially_completed': 0, 'not_completed': 0, 'not_reported': 0}
        for row in rows:
            key = {'COMPLETED': 'completed', 'PARTIALLY_COMPLETED': 'partially_completed', 'NOT_COMPLETED': 'not_completed'}.get(row.status)
            if key:
                counts[key] += 1
            else:
                counts['not_reported'] += 1
        reported = counts['completed'] + counts['partially_completed'] + counts['not_completed']
        points = counts['completed']
        counts['reporting_coverage_percent'] = round(reported / counts['scheduled'] * 100, 1) if counts['scheduled'] else None
        counts['completion_percent'] = round(points / reported * 100, 1) if reported else None
        days.append({'date': day, **counts})
    total = len(all_rows)
    completed = sum(row.status == 'COMPLETED' for row in all_rows)
    partial = sum(row.status == 'PARTIALLY_COMPLETED' for row in all_rows)
    not_completed = sum(row.status == 'NOT_COMPLETED' for row in all_rows)
    not_reported = total - completed - partial - not_completed
    reported = completed + partial + not_completed
    by_activity: dict[tuple[str, str], dict] = {}
    for row in all_rows:
        key = (row.activity_name, row.category)
        item = by_activity.setdefault(key, {'activity_name': row.activity_name, 'category': row.category, 'weekly_target': 0, 'completed': 0, 'partially_completed': 0, 'not_completed': 0, 'not_reported': 0})
        item['weekly_target'] += 1
        outcome = {'COMPLETED': 'completed', 'PARTIALLY_COMPLETED': 'partially_completed', 'NOT_COMPLETED': 'not_completed'}.get(row.status, 'not_reported')
        item[outcome] += 1
    return {'child': _child_json(child), 'week_start': start, 'week_end': start + timedelta(days=6),
            'total_scheduled': total, 'completed': completed, 'partially_completed': partial,
            'not_completed': not_completed, 'not_reported': not_reported,
            'reporting_coverage_percent': round(reported / total * 100, 1) if total else None,
            'completion_percent': round(completed / reported * 100, 1) if reported else None,
            'days': days, 'activities': list(by_activity.values())}


@router.post('/{child_id}/incidents', status_code=status.HTTP_201_CREATED)
def report_incident(child_id: int, payload: IncidentCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    member = _membership(db, current)
    child = _child(db, child_id, member)
    incident = ChildIncident(child_id=child.id, family_id=member.family_id, reported_by=current.id,
                             category=payload.category, description=payload.description.strip())
    db.add(incident)
    db.commit()
    db.refresh(incident)
    try:
        child_name = child.name
        body = f'{child_name}: {incident.category.replace("_", " ")} — {incident.description[:120]} (reported by {current.name} at {incident.created_at.isoformat()})'
        notify_users(db, recipient_ids=family_recipient_ids(db, member.family_id), family_id=member.family_id,
                     category='family_membership_updates', event_type='child_incident_reported',
                     title=f'{child_name}: {incident.category.replace("_", " ")}', body=body,
                     entity_id=str(incident.id), deep_link=f'synchronicity://family/{member.family_id}/children',
                     exclude_user_id=current.id, bypass_preferences=True)
    except Exception as exc:
        # Incident persistence is authoritative; notification failures are logged and never roll it back.
        import logging
        logging.getLogger(__name__).exception('Incident %s saved; FCM notification dispatch failed: %s', incident.id, exc)
    return {**_incident_json(incident), 'child_name': child.name, 'reporter_name': current.name}
