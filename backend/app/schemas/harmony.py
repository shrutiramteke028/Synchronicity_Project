from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class HarmonyCandidate(BaseModel):
    start: datetime
    end: datetime
    timezones: list[str]
    harmony_score: float = Field(ge=0, le=100)
    available_members: int = Field(ge=0)
    total_members: int = Field(ge=0)
    conflicts: list[str]
    explanation: list[str]
    prediction_summary: list[str] = Field(default_factory=list)


class HarmonyRecommendationsResponse(BaseModel):
    complete: bool
    time_min: datetime
    time_max: datetime
    candidates: list[HarmonyCandidate]
    unavailable_reason: str | None = None
    policy: dict[str, int]


class HarmonyRecommendationResponse(BaseModel):
    id: int
    family_id: int
    start: datetime
    end: datetime
    harmony_score: float
    available_members: int
    total_members: int
    timezones: list[str]
    conflicts: list[str]
    explanation: list[str]
    prediction_summary: list[str]
    created_at: datetime


class HarmonyRunResponse(BaseModel):
    run_id: int
    recommendations: list[HarmonyRecommendationResponse]


class SchedulingProposalCreate(BaseModel):
    recommendation_id: int


class ProposalResponseRequest(BaseModel):
    response: str = Field(pattern='^(ACCEPT|DECLINE)$')
    reason: str | None = Field(default=None, max_length=512)
    preferred_time: datetime | None = None


class ProposalResponseItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    response: str
    reason: str | None
    preferred_time: datetime | None
    created_at: datetime


class SchedulingProposalResponse(BaseModel):
    id: int
    family_id: int
    recommendation: HarmonyRecommendationResponse
    proposer_id: int
    status: str
    invalid_reason: str | None
    confirmed_at: datetime | None
    responses: list[ProposalResponseItem]
    created_at: datetime
    updated_at: datetime
