from datetime import datetime

from pydantic import BaseModel, Field

from app.models import AvailabilityStatus, JoinRequestStatus, UserRole


class FamilyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class FamilyResponse(BaseModel):
    id: int
    name: str
    creator_id: int
    timezone: str = 'UTC'

    model_config = {'from_attributes': True}


class FamilyMembershipResponse(BaseModel):
    has_family: bool
    family: FamilyResponse | None = None
    role: UserRole | None = None


class InvitationResponse(BaseModel):
    id: int
    family_id: int
    code: str
    link: str
    expires_at: datetime | None = None

    model_config = {'from_attributes': True}


class FamilyCreateResponse(BaseModel):
    family: FamilyResponse
    role: UserRole
    invitation: InvitationResponse


class InvitationValidationResponse(BaseModel):
    family: FamilyResponse


class JoinRequestCreateRequest(BaseModel):
    invitation_code: str = Field(min_length=1, max_length=128)

    model_config = {'extra': 'forbid'}


class JoinRequestResponse(BaseModel):
    id: int
    family: FamilyResponse
    status: JoinRequestStatus
    created_at: datetime
    reviewed_at: datetime | None = None

    model_config = {'from_attributes': True}


class MyJoinRequestResponse(BaseModel):
    has_request: bool
    request: JoinRequestResponse | None = None


class AdminJoinRequestResponse(JoinRequestResponse):
    user_id: int
    user_name: str
    user_email: str


class AdminJoinRequestListResponse(BaseModel):
    requests: list[AdminJoinRequestResponse]


class FamilyMemberResponse(BaseModel):
    id: int
    user_id: int
    name: str
    email: str
    role: UserRole
    joined_at: datetime
    current_timezone: str
    availability: AvailabilityStatus
    google_calendar_connected: bool
    emergency_busy: bool


class AvailabilityResponse(BaseModel):
    home_timezone: str
    current_timezone: str
    availability: AvailabilityStatus
    timezone_setup_completed: bool
    sleep_start_minutes: int | None
    sleep_end_minutes: int | None


class AvailabilityUpdateRequest(BaseModel):
    current_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    home_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    availability: AvailabilityStatus | None = None
    sleep_start_minutes: int | None = Field(default=None, ge=0, le=1439)
    sleep_end_minutes: int | None = Field(default=None, ge=0, le=1439)

    model_config = {'extra': 'forbid'}


class FamilyMemberListResponse(BaseModel):
    family: FamilyResponse
    members: list[FamilyMemberResponse]
