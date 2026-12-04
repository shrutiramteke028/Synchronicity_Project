import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, status
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_membership, get_current_user
from app.db.database import get_db
from app.models import FamilyMember, HarmonyRecommendation, ProposalResponse, SchedulingProposal, User
from app.schemas.harmony import HarmonyCandidate, HarmonyRecommendationResponse, HarmonyRecommendationsResponse, HarmonyRunResponse, ProposalResponseItem, ProposalResponseRequest, SchedulingProposalCreate, SchedulingProposalResponse
from app.services.harmony_engine import POLICY, calculate_harmony, collect_member_inputs
from app.services.availability_prediction import predict_user
from app.services.google_calendar_service import GoogleCalendarAuthorizationError, connection_is_usable, fetch_free_busy
from app.services.harmony_engine import _sleeping
from app.services.notification_service import family_recipient_ids, notify_users

router = APIRouter(prefix='/harmony', tags=['harmony'])


@router.get('/recommendations', response_model=HarmonyRecommendationsResponse)
def get_recommendations(
    time_min: datetime | None = Query(default=None),
    time_max: datetime | None = Query(default=None),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HarmonyRecommendationsResponse:
    start = time_min or datetime.now(timezone.utc)
    end = time_max or start + timedelta(days=7)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if end <= start:
        raise HTTPException(status_code=422, detail='time_max must be after time_min')
    if end - start > timedelta(days=14):
        raise HTTPException(status_code=422, detail='Recommendation window cannot exceed 14 days')

    membership = get_current_membership(db, current.id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Family membership is required',
        )
    users = list(
        db.scalars(
            select(User)
            .join(FamilyMember, FamilyMember.user_id == User.id)
            .where(FamilyMember.family_id == membership.family_id)
            .order_by(FamilyMember.joined_at, FamilyMember.id)
        ).all()
    )
    member_inputs, unknown_members = collect_member_inputs(users, start, end)
    if unknown_members:
        return HarmonyRecommendationsResponse(
            complete=False,
            time_min=start,
            time_max=end,
            candidates=[],
            unavailable_reason=(
                'Recommendations are incomplete because calendar data is unavailable for: '
                + ', '.join(unknown_members)
            ),
            policy=POLICY,
        )

    candidates = calculate_harmony(member_inputs, start, end)
    prediction_summaries = {}
    for candidate in candidates:
        predictions = [predict_user(db, user, candidate.start, candidate.end) for user in users]
        predicted = [prediction for prediction in predictions if prediction.is_prediction]
        if predicted:
            prediction_summaries[candidate.start] = [
                f'{len(predicted)} member prediction(s) are advisory only; confirmed calendar, sleep, and manual states remain authoritative.'
            ]
    return HarmonyRecommendationsResponse(
        complete=True,
        time_min=start,
        time_max=end,
        candidates=[
            HarmonyCandidate(
                start=item.start,
                end=item.end,
                timezones=list(item.timezones),
                harmony_score=item.score,
                available_members=item.available_members,
                total_members=item.total_members,
                conflicts=list(item.conflicts),
                explanation=list(item.explanation),
                prediction_summary=prediction_summaries.get(item.start, []),
            )
            for item in candidates
        ],
        unavailable_reason=None if candidates else 'No non-overlapping common windows matched the configured constraints.',
        policy=POLICY,
    )


def _recommendation_response(row: HarmonyRecommendation) -> HarmonyRecommendationResponse:
    return HarmonyRecommendationResponse(
        id=row.id,
        family_id=row.family_id,
        start=row.start_at,
        end=row.end_at,
        harmony_score=row.harmony_score,
        available_members=row.available_members,
        total_members=row.total_members,
        timezones=json.loads(row.timezones_json),
        conflicts=json.loads(row.conflicts_json),
        explanation=json.loads(row.explanation_json),
        prediction_summary=json.loads(row.prediction_summary_json),
        created_at=row.created_at,
    )


def _proposal_response(row: SchedulingProposal, db: Session) -> SchedulingProposalResponse:
    recommendation = db.get(HarmonyRecommendation, row.recommendation_id)
    responses = db.scalars(
        select(ProposalResponse).where(ProposalResponse.proposal_id == row.id).order_by(ProposalResponse.created_at)
    ).all()
    return SchedulingProposalResponse(
        id=row.id,
        family_id=row.family_id,
        recommendation=_recommendation_response(recommendation),
        proposer_id=row.proposer_id,
        status=row.status,
        invalid_reason=row.invalid_reason,
        confirmed_at=row.confirmed_at,
        responses=[ProposalResponseItem.model_validate(item) for item in responses],
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _persist_recommendations(current: User, db: Session, result: HarmonyRecommendationsResponse) -> list[HarmonyRecommendation]:
    membership = get_current_membership(db, current.id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Family membership is required')
    rows: list[HarmonyRecommendation] = []
    for candidate in result.candidates:
        row = db.scalar(
            select(HarmonyRecommendation).where(
                HarmonyRecommendation.family_id == membership.family_id,
                HarmonyRecommendation.start_at == candidate.start,
                HarmonyRecommendation.end_at == candidate.end,
            )
        )
        if row is None:
            row = HarmonyRecommendation(
                family_id=membership.family_id,
                created_by=current.id,
                start_at=candidate.start,
                end_at=candidate.end,
                harmony_score=candidate.harmony_score,
                available_members=candidate.available_members,
                total_members=candidate.total_members,
                timezones_json=json.dumps(candidate.timezones),
                conflicts_json=json.dumps(candidate.conflicts),
                explanation_json=json.dumps(candidate.explanation),
                prediction_summary_json=json.dumps(candidate.prediction_summary),
            )
            db.add(row)
            db.flush()
        rows.append(row)
    db.commit()
    return rows


@router.post('/runs', response_model=HarmonyRunResponse)
def create_harmony_run(
    time_min: datetime | None = Query(default=None),
    time_max: datetime | None = Query(default=None),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HarmonyRunResponse:
    result = get_recommendations(time_min, time_max, current, db)
    rows = _persist_recommendations(current, db, result)
    return HarmonyRunResponse(run_id=rows[0].id if rows else 0, recommendations=[_recommendation_response(row) for row in rows])


@router.get('/runs/{run_id}', response_model=HarmonyRunResponse)
def get_harmony_run(run_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> HarmonyRunResponse:
    membership = get_current_membership(db, current.id)
    row = db.scalar(select(HarmonyRecommendation).where(HarmonyRecommendation.id == run_id))
    if membership is None or row is None or row.family_id != membership.family_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Harmony recommendation not found')
    return HarmonyRunResponse(run_id=row.id, recommendations=[_recommendation_response(row)])


def _proposal_family_member(current: User, db: Session, family_id: int) -> FamilyMember:
    membership = db.scalar(select(FamilyMember).where(FamilyMember.user_id == current.id, FamilyMember.family_id == family_id))
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Family membership is required')
    return membership


@router.post('/runs/{run_id}/proposals', response_model=SchedulingProposalResponse, status_code=status.HTTP_201_CREATED)
def create_scheduling_proposal(run_id: int, payload: SchedulingProposalCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> SchedulingProposalResponse:
    membership = get_current_membership(db, current.id)
    recommendation = db.get(HarmonyRecommendation, payload.recommendation_id)
    if membership is None or recommendation is None or recommendation.family_id != membership.family_id or recommendation.id != run_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Harmony recommendation not found')
    proposal = SchedulingProposal(family_id=membership.family_id, recommendation_id=recommendation.id, proposer_id=current.id)
    db.add(proposal)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        proposal = db.scalar(select(SchedulingProposal).where(SchedulingProposal.recommendation_id == recommendation.id, SchedulingProposal.proposer_id == current.id))
    db.refresh(proposal)
    notify_users(db, recipient_ids=family_recipient_ids(db, membership.family_id), family_id=membership.family_id, category='family_membership_updates', event_type='scheduling_proposal_created', title='New family time proposal', body=f'{current.name} proposed a family meeting time.', entity_id=str(proposal.id), deep_link=f'synchronicity://family/{membership.family_id}/availability', exclude_user_id=current.id)
    return _proposal_response(proposal, db)


@router.get('/proposals', response_model=None)
def list_scheduling_proposals(format: str | None = Query(default=None), current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[SchedulingProposalResponse] | dict[str, list[SchedulingProposalResponse]]:
    membership = get_current_membership(db, current.id)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Family membership is required')
    rows = db.scalars(select(SchedulingProposal).where(SchedulingProposal.family_id == membership.family_id).order_by(SchedulingProposal.created_at.desc())).all()
    items = [_proposal_response(row, db) for row in rows]
    return {'items': items} if format == 'object' else items


@router.get('/proposals/{proposal_id}', response_model=SchedulingProposalResponse)
def get_scheduling_proposal(proposal_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> SchedulingProposalResponse:
    row = db.get(SchedulingProposal, proposal_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Scheduling proposal not found')
    _proposal_family_member(current, db, row.family_id)
    return _proposal_response(row, db)


@router.post('/proposals/{proposal_id}/respond', response_model=SchedulingProposalResponse)
def respond_to_proposal(proposal_id: int, payload: ProposalResponseRequest, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> SchedulingProposalResponse:
    row = db.get(SchedulingProposal, proposal_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Scheduling proposal not found')
    membership = _proposal_family_member(current, db, row.family_id)
    if row.status not in {'PROPOSED', 'READY'}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail='This proposal is no longer accepting responses')
    response = db.scalar(select(ProposalResponse).where(ProposalResponse.proposal_id == row.id, ProposalResponse.user_id == current.id))
    if response is None:
        response = ProposalResponse(proposal_id=row.id, user_id=current.id, response=payload.response, reason=payload.reason, preferred_time=payload.preferred_time)
        db.add(response)
    else:
        response.response = payload.response
        response.reason = payload.reason
        response.preferred_time = payload.preferred_time
    if payload.response == 'DECLINE':
        row.status = 'DECLINED'
    else:
        member_count = db.query(FamilyMember).filter(FamilyMember.family_id == row.family_id).count()
        db.flush()
        accepted_count = db.query(ProposalResponse).filter(ProposalResponse.proposal_id == row.id, ProposalResponse.response == 'ACCEPT').count()
        if accepted_count >= member_count:
            row.status = 'READY'
    db.add(row)
    db.commit()
    db.refresh(row)
    notify_users(db, recipient_ids=family_recipient_ids(db, membership.family_id), family_id=membership.family_id, category='family_membership_updates', event_type='scheduling_proposal_response', title='Family proposal response', body=f'{current.name} responded {payload.response.lower()} to a proposed time.', entity_id=str(row.id), deep_link=f'synchronicity://family/{membership.family_id}/availability', exclude_user_id=current.id)
    return _proposal_response(row, db)


@router.post('/proposals/{proposal_id}/confirm', response_model=SchedulingProposalResponse)
def confirm_scheduling_proposal(proposal_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> SchedulingProposalResponse:
    row = db.get(SchedulingProposal, proposal_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Scheduling proposal not found')
    membership = _proposal_family_member(current, db, row.family_id)
    if row.status != 'READY':
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail='All family members must accept before confirmation')
    recommendation = db.get(HarmonyRecommendation, row.recommendation_id)
    if recommendation is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail='The recommendation no longer exists')
    users = db.scalars(select(User).join(FamilyMember, FamilyMember.user_id == User.id).where(FamilyMember.family_id == row.family_id)).all()
    for user in users:
        if user.emergency_busy or user.availability.value == 'BUSY':
            row.status = 'INVALID'
            row.invalid_reason = f'{user.name} is unavailable.'
            break
        if _sleeping(recommendation.start_at, user.current_timezone, user.sleep_start_minutes, user.sleep_end_minutes):
            row.status = 'INVALID'
            row.invalid_reason = f'{user.name} is within their sleep schedule.'
            break
        if connection_is_usable(user.google_calendar_connection):
            try:
                if any(item['start'] < recommendation.end_at and item['end'] > recommendation.start_at for item in fetch_free_busy(user.google_calendar_connection, recommendation.start_at, recommendation.end_at)):
                    row.status = 'INVALID'
                    row.invalid_reason = f'{user.name} has a Google Calendar conflict.'
                    break
            except GoogleCalendarAuthorizationError:
                row.status = 'INVALID'
                row.invalid_reason = f'Google Calendar could not be verified for {user.name}.'
                break
    else:
        row.status = 'CONFIRMED'
        row.confirmed_at = datetime.now(timezone.utc)
    db.add(row)
    db.commit()
    db.refresh(row)
    notify_users(db, recipient_ids=family_recipient_ids(db, membership.family_id), family_id=membership.family_id, category='family_membership_updates', event_type='scheduling_proposal_confirmed', title='Family time proposal updated', body='A proposed family time was confirmed or became invalid.', entity_id=str(row.id), deep_link=f'synchronicity://family/{membership.family_id}/availability', exclude_user_id=current.id)
    return _proposal_response(row, db)


@router.post('/proposals/{proposal_id}/cancel', response_model=SchedulingProposalResponse)
def cancel_scheduling_proposal(proposal_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> SchedulingProposalResponse:
    row = db.get(SchedulingProposal, proposal_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Scheduling proposal not found')
    membership = _proposal_family_member(current, db, row.family_id)
    if row.proposer_id != current.id and membership.role.name != 'ADMIN':
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Only the proposer or family admin can cancel this proposal')
    row.status = 'CANCELLED'
    db.add(row)
    db.commit()
    db.refresh(row)
    notify_users(db, recipient_ids=family_recipient_ids(db, membership.family_id), family_id=membership.family_id, category='family_membership_updates', event_type='scheduling_proposal_cancelled', title='Family time proposal cancelled', body='A family scheduling proposal was cancelled.', entity_id=str(row.id), deep_link=f'synchronicity://family/{membership.family_id}/availability', exclude_user_id=current.id)
    return _proposal_response(row, db)
