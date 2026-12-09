from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class LocationUpdateRequest(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

    @field_validator('latitude', 'longitude')
    @classmethod
    def finite_coordinate(cls, value: float) -> float:
        if value != value or value in (float('inf'), float('-inf')):
            raise ValueError('Coordinates must be finite')
        return value


class LocationTimezoneRequest(LocationUpdateRequest):
    pass


class LocationTimezoneResponse(BaseModel):
    timezone: str
    local_time: datetime
    changed: bool


class LocationShareStatus(BaseModel):
    is_sharing: bool
    last_updated: datetime | None = None
    latitude: float | None = None
    longitude: float | None = None


class FamilyLocationItem(BaseModel):
    user_id: int
    name: str
    latitude: float | None = None
    longitude: float | None = None
    last_updated: datetime
    is_stale: bool = False


class FamilyLocationsResponse(BaseModel):
    locations: list[FamilyLocationItem]
    stale_after_seconds: int
