from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


NotificationCategory = Literal[
    'availability_updates',
    'emergency_busy_alerts',
    'family_invitations',
    'family_membership_updates',
    'ai_prediction_suggestions',
    'location_sharing_updates',
]


class DeviceRegistrationRequest(BaseModel):
    device_token: str = Field(min_length=20, max_length=512)
    device_platform: Literal['android', 'ios', 'web', 'unknown'] = 'unknown'


class DeviceRegistrationResponse(BaseModel):
    registered: bool
    device_platform: str


class DeviceUnregistrationRequest(BaseModel):
    device_token: str = Field(min_length=20, max_length=512)


class NotificationPreferencesResponse(BaseModel):
    availability_updates: bool
    emergency_busy_alerts: bool
    family_invitations: bool
    family_membership_updates: bool
    ai_prediction_suggestions: bool
    location_sharing_updates: bool


class NotificationPreferencesUpdate(BaseModel):
    availability_updates: bool | None = None
    emergency_busy_alerts: bool | None = None
    family_invitations: bool | None = None
    family_membership_updates: bool | None = None
    ai_prediction_suggestions: bool | None = None
    location_sharing_updates: bool | None = None


class NotificationHistoryItem(BaseModel):
    id: int
    event_type: str
    category: str
    entity_id: str | None
    deep_link: str | None
    title: str
    body: str
    delivered: bool
    is_read: bool
    created_at: datetime

    model_config = {'from_attributes': True}
