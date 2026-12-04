from datetime import datetime

from pydantic import BaseModel, Field


class AvailabilityPrediction(BaseModel):
    user_id: int
    interval_start: datetime
    interval_end: datetime
    predicted_status: str
    probability: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    prediction_source: str
    is_confirmed: bool
    is_prediction: bool
    explanation: list[str]
    calendar_conflict: bool
    sleep_conflict: bool
    emergency_busy: bool


class PredictionResponse(BaseModel):
    time_min: datetime
    time_max: datetime
    predictions: list[AvailabilityPrediction]
    cold_start: bool
    model_message: str


class ModelEvaluationResponse(BaseModel):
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
