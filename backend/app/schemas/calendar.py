from datetime import datetime

from pydantic import BaseModel, Field


class CalendarStatusResponse(BaseModel):
    connected: bool
    account_identifier: str | None = None


class CalendarConnectResponse(BaseModel):
    authorization_url: str


class BusyInterval(BaseModel):
    start: datetime
    end: datetime


class FreeBusyResponse(BaseModel):
    connected: bool
    timezone: str
    time_min: datetime
    time_max: datetime
    busy_intervals: list[BusyInterval]
    unavailable_reason: str | None = None


class CommonAvailabilityResponse(BaseModel):
    complete: bool
    time_min: datetime
    time_max: datetime
    common_free_intervals: list[BusyInterval]
    unavailable_reason: str | None = None


class EmergencyStatusResponse(BaseModel):
    emergency_busy: bool


class EmergencyStatusUpdate(BaseModel):
    emergency_busy: bool
