"""Pydantic request schemas for child profiles, routines, schedules, and incidents."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _ChildSchema(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ChildCreate(_ChildSchema):
    name: str = Field(min_length=1, max_length=120)
    date_of_birth: date | None = None
    photo_url: str | None = Field(default=None, max_length=1024)
    additional_info: str | None = None

    @field_validator('name')
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError('Child name cannot be empty')
        return value


class ChildUpdate(_ChildSchema):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    date_of_birth: date | None = None
    photo_url: str | None = Field(default=None, max_length=1024)
    additional_info: str | None = None

    @field_validator('name')
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError('Child name cannot be null')
        value = value.strip()
        if not value:
            raise ValueError('Child name cannot be empty')
        return value


class RoutineCreate(_ChildSchema):
    activity_name: str = Field(min_length=1, max_length=120)
    category: str = Field(default='OTHER', min_length=1, max_length=32)
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int | None = Field(default=None, ge=1, le=1440)
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    weekdays: list[int] = Field(min_length=1, max_length=7)
    description: str | None = None

    @field_validator('activity_name', 'category')
    @classmethod
    def strip_nonempty_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError('Value cannot be empty')
        return value

    @field_validator('weekdays')
    @classmethod
    def validate_weekdays(cls, value: list[int]) -> list[int]:
        if any(day < 0 or day > 6 for day in value):
            raise ValueError('Weekdays must be between 0 and 6')
        if len(set(value)) != len(value):
            raise ValueError('Weekdays must not contain duplicates')
        return value

    @model_validator(mode='after')
    def validate_time_range(self):
        if self.end_minute is not None and self.end_minute <= self.start_minute:
            raise ValueError('End time must be after start time')
        if self.duration_minutes is not None and self.start_minute + self.duration_minutes > 1440:
            raise ValueError('End time must be within the selected day')
        return self


class RoutineUpdate(_ChildSchema):
    activity_name: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, min_length=1, max_length=32)
    start_minute: int | None = Field(default=None, ge=0, lt=1440)
    end_minute: int | None = Field(default=None, ge=1, le=1440)
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    weekdays: list[int] | None = Field(default=None, min_length=1, max_length=7)
    description: str | None = None
    is_active: bool | None = None

    @field_validator('activity_name', 'category')
    @classmethod
    def strip_nonempty_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError('Value cannot be empty')
        return value

    @field_validator('weekdays')
    @classmethod
    def validate_optional_weekdays(cls, value: list[int] | None) -> list[int] | None:
        if value is not None:
            if any(day < 0 or day > 6 for day in value):
                raise ValueError('Weekdays must be between 0 and 6')
            if len(set(value)) != len(value):
                raise ValueError('Weekdays must not contain duplicates')
        return value

    @model_validator(mode='after')
    def validate_time_range(self):
        if self.end_minute is not None and self.start_minute is not None and self.end_minute <= self.start_minute:
            raise ValueError('End time must be after start time')
        if self.duration_minutes is not None and self.start_minute is not None and self.start_minute + self.duration_minutes > 1440:
            raise ValueError('End time must be within the selected day')
        return self


class _DailyStatusUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')

    occurrence_id: int = Field(gt=0)
    status: Literal['COMPLETED', 'PARTIALLY_COMPLETED', 'NOT_COMPLETED']


class DailyStatusBatch(_ChildSchema):
    updates: list[_DailyStatusUpdate]


class IncidentCreate(_ChildSchema):
    category: Literal['INJURY', 'ILLNESS', 'ACCIDENT', 'SCHOOL_EMERGENCY', 'OTHER']
    description: str = Field(min_length=1, max_length=1000)

    @field_validator('description')
    @classmethod
    def validate_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError('Incident description cannot be empty')
        return value


class OccurrenceScheduleUpdate(_ChildSchema):
    activity_name: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, min_length=1, max_length=32)
    start_minute: int | None = Field(default=None, ge=0, lt=1440)
    end_minute: int | None = Field(default=None, ge=1, le=1440)
    description: str | None = None

    @field_validator('activity_name', 'category')
    @classmethod
    def strip_nonempty_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError('Value cannot be empty')
        return value

    @model_validator(mode='after')
    def validate_time_range(self):
        if self.start_minute is not None and self.end_minute is not None and self.end_minute <= self.start_minute:
            raise ValueError('End time must be after start time')
        return self
