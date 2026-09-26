from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models import Family, FamilyMember, User, UserRole
from app.schemas.family import (
    FamilyCreateRequest,
    FamilyCreateResponse,
    FamilyMembershipResponse,
    FamilyResponse,
)

router = APIRouter(prefix='/family', tags=['family'])


@router.get('/me', response_model=FamilyMembershipResponse)
def get_my_family(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyMembershipResponse:
    membership = db.scalar(
        select(FamilyMember)
        .where(FamilyMember.user_id == current.id)
        .order_by(FamilyMember.id)
    )
    if membership is None:
        return FamilyMembershipResponse(has_family=False)

    return FamilyMembershipResponse(
        has_family=True,
        family=FamilyResponse.model_validate(membership.family),
        role=membership.role,
    )


@router.post('', response_model=FamilyCreateResponse, status_code=status.HTTP_201_CREATED)
def create_family(
    payload: FamilyCreateRequest,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyCreateResponse:
    family_name = payload.name.strip()
    if not family_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail='Family name is required',
        )

    existing = db.scalar(
        select(FamilyMember)
        .where(FamilyMember.user_id == current.id)
        .order_by(FamilyMember.id)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='You already belong to a family',
        )

    family = Family(name=family_name, creator_id=current.id)
    db.add(family)
    db.flush()

    membership = FamilyMember(
        family_id=family.id,
        user_id=current.id,
        role=UserRole.ADMIN,
    )
    db.add(membership)
    db.commit()
    db.refresh(family)

    return FamilyCreateResponse(
        family=FamilyResponse.model_validate(family),
        role=membership.role,
    )
