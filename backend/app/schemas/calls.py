from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CallSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    family_id: int
    initiated_by: int
    status: str
    started_at: datetime
    ended_at: datetime | None
    room_expires_at: datetime


class CallParticipantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    joined_at: datetime
    left_at: datetime | None


class CallDetails(CallSummary):
    participants: list[CallParticipantResponse]


class CallJoinResponse(BaseModel):
    call: CallDetails
    livekit_url: str
    livekit_token: str
    token_expires_at: datetime


class ActiveCallResponse(BaseModel):
    call: CallDetails | None
