from pydantic import BaseModel, Field

from app.models import UserRole


class FamilyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class FamilyResponse(BaseModel):
    id: int
    name: str
    creator_id: int

    model_config = {'from_attributes': True}


class FamilyMembershipResponse(BaseModel):
    has_family: bool
    family: FamilyResponse | None = None
    role: UserRole | None = None


class FamilyCreateResponse(BaseModel):
    family: FamilyResponse
    role: UserRole
