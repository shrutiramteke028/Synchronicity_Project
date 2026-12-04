from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import log
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_membership
from app.models import AvailabilityHistory, AvailabilityStatus, FamilyMember, User
from app.services.harmony_engine import _sleeping

STATUSES = ('AVAILABLE', 'BUSY', 'SLEEPING', 'UNAVAILABLE')
MIN_TRAINING_ROWS = 8
MIN_TRAINING_CLASSES = 2


@dataclass(frozen=True)
class Prediction:
    user_id: int
    interval_start: datetime
    interval_end: datetime
    predicted_status: str
    probability: float
    confidence: float
    prediction_source: str
    is_confirmed: bool
    is_prediction: bool
    explanation: list[str]
    calendar_conflict: bool
    sleep_conflict: bool
    emergency_busy: bool


@dataclass(frozen=True)
class ModelEvaluation:
    trained: bool
    cold_start: bool
    sample_count: int
    class_count: int
    accuracy: float | None
    precision: float | None
    recall: float | None
    f1_score: float | None
    confusion_matrix: dict[str, dict[str, int]]
    message: str


def _local_key(user: User, value: datetime) -> tuple[int, int]:
    local = value.astimezone(ZoneInfo(user.current_timezone))
    return local.weekday(), local.hour


def _rows(db: Session, family_id: int, user_id: int | None = None) -> list[AvailabilityHistory]:
    query = select(AvailabilityHistory).where(AvailabilityHistory.family_id == family_id)
    if user_id is not None:
        query = query.where(AvailabilityHistory.user_id == user_id)
    return list(db.scalars(query.order_by(AvailabilityHistory.observed_at)).all())


def record_observation(
    db: Session,
    user: User,
    *,
    source: str,
    interval_start: datetime | None = None,
    status: str | None = None,
    calendar_conflict: bool = False,
    sleep_conflict: bool = False,
) -> None:
    membership = get_current_membership(db, user.id)
    if membership is None:
        return
    observed_at = datetime.now(timezone.utc)
    start = interval_start or observed_at.replace(second=0, microsecond=0)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    status_value = status or ('UNAVAILABLE' if user.emergency_busy else user.availability.value)
    end = start + timedelta(minutes=30)
    if end <= start:
        raise ValueError('Historical observation interval must have a positive duration')
    row = AvailabilityHistory(
        user_id=user.id,
        family_id=membership.family_id,
        interval_start=start,
        observed_at=observed_at,
        interval_end=end,
        status=status_value,
        source=source,
        timezone=user.current_timezone,
        calendar_conflict=calendar_conflict,
        sleep_conflict=sleep_conflict or _sleeping(
            start,
            user.current_timezone,
            user.sleep_start_minutes,
            user.sleep_end_minutes,
        ),
        emergency_busy=user.emergency_busy,
    )
    db.add(row)


def _evaluate(rows: list[AvailabilityHistory]) -> ModelEvaluation:
    if len(rows) < MIN_TRAINING_ROWS or len({row.status for row in rows}) < MIN_TRAINING_CLASSES:
        return ModelEvaluation(
            trained=False,
            cold_start=True,
            sample_count=len(rows),
            class_count=len({row.status for row in rows}),
            accuracy=None,
            precision=None,
            recall=None,
            f1_score=None,
            confusion_matrix={},
            message='Cold start: real historical observations are insufficient for training.',
        )
    split = max(1, int(len(rows) * 0.8))
    train, test = rows[:split], rows[split:]
    if not test:
        return ModelEvaluation(True, False, len(rows), len({r.status for r in rows}), None, None, None, None, {}, 'Model trained; evaluation set is empty.')
    counts: dict[tuple[int, int], Counter[str]] = defaultdict(Counter)
    global_counts: Counter[str] = Counter()
    for row in train:
        local = row.interval_start.astimezone(ZoneInfo(row.timezone))
        counts[(local.weekday(), local.hour)][row.status] += 1
        global_counts[row.status] += 1
    matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    correct = 0
    for row in test:
        local = row.interval_start.astimezone(ZoneInfo(row.timezone))
        bucket = counts.get((local.weekday(), local.hour), global_counts)
        predicted = max(STATUSES, key=lambda label: (bucket[label], label))
        matrix[row.status][predicted] += 1
        correct += predicted == row.status
    accuracy = correct / len(test)
    per_class = []
    for label in STATUSES:
        tp = matrix[label].get(label, 0)
        fp = sum(matrix[actual].get(label, 0) for actual in STATUSES if actual != label)
        fn = sum(matrix[label].get(other, 0) for other in STATUSES if other != label)
        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / (tp + fn) if tp + fn else 0
        per_class.append((precision, recall))
    precision = sum(item[0] for item in per_class) / len(STATUSES)
    recall = sum(item[1] for item in per_class) / len(STATUSES)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    return ModelEvaluation(True, False, len(rows), len({r.status for r in rows}), accuracy, precision, recall, f1, {key: dict(value) for key, value in matrix.items()}, 'Chronological holdout evaluation completed.')


def evaluate_family(db: Session, family_id: int, user_id: int | None = None) -> ModelEvaluation:
    return _evaluate(_rows(db, family_id, user_id))


def predict_user(
    db: Session,
    user: User,
    start: datetime,
    end: datetime,
    *,
    calendar_conflict: bool = False,
) -> Prediction:
    start = start.astimezone(timezone.utc) if start.tzinfo else start.replace(tzinfo=timezone.utc)
    end = end.astimezone(timezone.utc) if end.tzinfo else end.replace(tzinfo=timezone.utc)
    sleep_conflict = _sleeping(start, user.current_timezone, user.sleep_start_minutes, user.sleep_end_minutes)
    if user.emergency_busy:
        return Prediction(user.id, start, end, 'UNAVAILABLE', 1.0, 1.0, 'emergency_override', True, False, ['Emergency Busy is authoritative.'], calendar_conflict, sleep_conflict, True)
    if sleep_conflict:
        return Prediction(user.id, start, end, 'SLEEPING', 1.0, 1.0, 'sleep_schedule', True, False, ['The interval is inside the member’s saved local sleep schedule.'], calendar_conflict, True, False)
    if calendar_conflict:
        return Prediction(user.id, start, end, 'BUSY', 1.0, 1.0, 'confirmed_calendar', True, False, ['A confirmed Google Calendar conflict is authoritative.'], True, False, False)
    if user.availability == AvailabilityStatus.BUSY:
        return Prediction(user.id, start, end, 'BUSY', 1.0, 1.0, 'manual_availability', True, False, ['The member’s confirmed manual availability is BUSY.'], False, False, False)

    membership = get_current_membership(db, user.id)
    rows = _rows(db, membership.family_id if membership else -1, user.id)
    if len(rows) < MIN_TRAINING_ROWS or len({row.status for row in rows}) < MIN_TRAINING_CLASSES:
        return Prediction(user.id, start, end, 'UNKNOWN', 0.2, 0.2, 'cold_start', False, True, ['Limited confidence because sufficient real historical observations are not available yet.'], False, False, False)

    counts: dict[tuple[int, int], Counter[str]] = defaultdict(Counter)
    for row in rows:
        local = row.interval_start.astimezone(ZoneInfo(row.timezone))
        counts[(local.weekday(), local.hour)][row.status] += 1
    local = start.astimezone(ZoneInfo(user.current_timezone))
    bucket = counts.get((local.weekday(), local.hour), Counter())
    total = sum(bucket.values())
    probabilities = {label: (bucket[label] + 1) / (total + len(STATUSES)) for label in STATUSES}
    predicted = max(probabilities, key=probabilities.get)
    confidence = probabilities[predicted]
    frequency = bucket[predicted]
    return Prediction(user.id, start, end, predicted, round(confidence, 4), round(confidence, 4), 'historical_pattern_model', False, True, [f'The historical pattern model observed {frequency} comparable local weekday/hour observation(s) for {predicted}.', 'No confirmed calendar, sleep, or emergency conflict was detected.'], False, False, False)


def predict_family(db: Session, users: list[User], start: datetime, end: datetime) -> list[Prediction]:
    return [predict_user(db, user, start, end) for user in users]
