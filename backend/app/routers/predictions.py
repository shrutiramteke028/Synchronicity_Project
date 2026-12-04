from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_membership, get_current_user
from app.db.database import get_db
from app.models import FamilyMember, User, UserRole
from app.schemas.predictions import AvailabilityPrediction, ModelEvaluationResponse, PredictionResponse
from app.services.availability_prediction import evaluate_family, predict_user
from app.services.google_calendar_service import GoogleCalendarAuthorizationError, connection_is_usable, fetch_free_busy

router = APIRouter(prefix='/predictions', tags=['predictions'])


def _window(time_min: datetime | None, time_max: datetime | None) -> tuple[datetime, datetime]:
    start = time_min or datetime.now(timezone.utc)
    end = time_max or start + timedelta(hours=1)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if end <= start or end - start > timedelta(days=14):
        raise HTTPException(status_code=422, detail='Prediction window must be after start and no longer than 14 days')
    return start, end


def _family_users(db: Session, current: User) -> tuple[int, list[User]]:
    membership = get_current_membership(db, current.id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Family membership is required')
    users = list(db.scalars(select(User).join(FamilyMember, FamilyMember.user_id == User.id).where(FamilyMember.family_id == membership.family_id)).all())
    return membership.family_id, users


def _calendar_conflict(user: User, start: datetime, end: datetime) -> bool:
    connection = user.google_calendar_connection
    if not connection_is_usable(connection):
        return False
    try:
        intervals = fetch_free_busy(connection, start, end)
    except GoogleCalendarAuthorizationError:
        return False
    return any(item['start'] < end and item['end'] > start for item in intervals)


@router.get('/family', response_model=PredictionResponse)
def get_family_predictions(
    time_min: datetime | None = Query(default=None),
    time_max: datetime | None = Query(default=None),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PredictionResponse:
    start, end = _window(time_min, time_max)
    family_id, users = _family_users(db, current)
    results = [predict_user(db, user, start, end, calendar_conflict=_calendar_conflict(user, start, end)) for user in users]
    evaluation = evaluate_family(db, family_id)
    return PredictionResponse(
        time_min=start,
        time_max=end,
        predictions=[AvailabilityPrediction.model_validate(item.__dict__) for item in results],
        cold_start=evaluation.cold_start,
        model_message=evaluation.message,
    )


@router.get('/members/{user_id}', response_model=PredictionResponse)
def get_member_predictions(
    user_id: int,
    time_min: datetime | None = Query(default=None),
    time_max: datetime | None = Query(default=None),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PredictionResponse:
    start, end = _window(time_min, time_max)
    family_id, _ = _family_users(db, current)
    member = db.scalar(select(User).join(FamilyMember, FamilyMember.user_id == User.id).where(FamilyMember.user_id == user_id, FamilyMember.family_id == family_id))
    if member is None:
        raise HTTPException(status_code=404, detail='Family member not found')
    result = [predict_user(db, member, start, end, calendar_conflict=_calendar_conflict(member, start, end))]
    evaluation = evaluate_family(db, family_id, member.id)
    return PredictionResponse(
        time_min=start,
        time_max=end,
        predictions=[AvailabilityPrediction.model_validate(item.__dict__) for item in result],
        cold_start=evaluation.cold_start,
        model_message=evaluation.message,
    )


@router.get('/evaluation', response_model=ModelEvaluationResponse)
def get_evaluation(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ModelEvaluationResponse:
    family_id, _ = _family_users(db, current)
    return ModelEvaluationResponse.model_validate(evaluate_family(db, family_id).__dict__)


@router.post('/retrain', response_model=ModelEvaluationResponse)
def retrain(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ModelEvaluationResponse:
    family_id, _ = _family_users(db, current)
    membership = get_current_membership(db, current.id)
    if membership is None or membership.role != UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Family admin access is required')
    return ModelEvaluationResponse.model_validate(evaluate_family(db, family_id).__dict__)
