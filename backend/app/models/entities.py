from datetime import datetime
from enum import Enum

from sqlalchemy import Boolean, DateTime, Enum as SqlEnum, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class UserRole(str, Enum):
    ADMIN = 'ADMIN'
    MEMBER = 'MEMBER'


class JoinRequestStatus(str, Enum):
    PENDING = 'PENDING'
    APPROVED = 'APPROVED'
    REJECTED = 'REJECTED'


class AvailabilityStatus(str, Enum):
    AVAILABLE = 'AVAILABLE'
    MAYBE = 'MAYBE'
    BUSY = 'BUSY'


class User(Base):
    __tablename__ = 'users'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    home_timezone: Mapped[str] = mapped_column(String(64), nullable=False, default='UTC')
    current_timezone: Mapped[str] = mapped_column(String(64), nullable=False, default='UTC')
    availability: Mapped[AvailabilityStatus] = mapped_column(
        SqlEnum(AvailabilityStatus, name='availabilitystatus'),
        nullable=False,
        default=AvailabilityStatus.AVAILABLE,
        server_default=AvailabilityStatus.AVAILABLE.value,
    )
    timezone_setup_completed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default='false',
    )
    emergency_busy: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default='false',
    )
    sleep_start_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_end_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    families_created: Mapped[list['Family']] = relationship(back_populates='creator')
    memberships: Mapped[list['FamilyMember']] = relationship(back_populates='user')
    google_calendar_connection: Mapped['GoogleCalendarConnection | None'] = relationship(
        back_populates='user',
        uselist=False,
        cascade='all, delete-orphan',
    )


class Family(Base):
    __tablename__ = 'families'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    creator_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default='UTC', server_default='UTC')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    creator: Mapped[User] = relationship(back_populates='families_created')
    members: Mapped[list['FamilyMember']] = relationship(back_populates='family', cascade='all, delete-orphan')
    invitations: Mapped[list['Invitation']] = relationship(back_populates='family', cascade='all, delete-orphan')
    join_requests: Mapped[list['JoinRequest']] = relationship(back_populates='family', cascade='all, delete-orphan')


class FamilyMember(Base):
    __tablename__ = 'family_members'
    __table_args__ = (
        UniqueConstraint('family_id', 'user_id', name='uq_family_member'),
        UniqueConstraint('user_id', name='uq_family_member_user'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    role: Mapped[UserRole] = mapped_column(SqlEnum(UserRole, name='userrole'), nullable=False, default=UserRole.MEMBER)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    family: Mapped[Family] = relationship(back_populates='members')
    user: Mapped[User] = relationship(back_populates='memberships')


class Invitation(Base):
    __tablename__ = 'invitations'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False)
    token: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    family: Mapped[Family] = relationship(back_populates='invitations')


class JoinRequest(Base):
    __tablename__ = 'join_requests'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    status: Mapped[JoinRequestStatus] = mapped_column(SqlEnum(JoinRequestStatus, name='joinrequeststatus'), nullable=False, default=JoinRequestStatus.PENDING)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    family: Mapped[Family] = relationship(back_populates='join_requests')


class GoogleCalendarConnection(Base):
    __tablename__ = 'google_calendar_connections'
    __table_args__ = (UniqueConstraint('user_id', name='uq_google_calendar_connection_user'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    google_account_identifier: Mapped[str | None] = mapped_column(String(255), nullable=True)
    encrypted_refresh_token: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    user: Mapped[User] = relationship(back_populates='google_calendar_connection')


class AvailabilityHistory(Base):
    __tablename__ = 'availability_history'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False, index=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False, index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    interval_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    calendar_conflict: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    sleep_conflict: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    emergency_busy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')


class DeviceToken(Base):
    __tablename__ = 'device_tokens'
    __table_args__ = (UniqueConstraint('device_token', name='uq_device_token'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False, index=True)
    device_token: Mapped[str] = mapped_column(String(512), nullable=False)
    device_platform: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationPreference(Base):
    __tablename__ = 'notification_preferences'
    __table_args__ = (UniqueConstraint('user_id', name='uq_notification_preferences_user'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False, index=True)
    availability_updates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    emergency_busy_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    family_invitations: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    family_membership_updates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    ai_prediction_suggestions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    location_sharing_updates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class NotificationHistory(Base):
    __tablename__ = 'notification_history'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False, index=True)
    family_id: Mapped[int | None] = mapped_column(ForeignKey('families.id'), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    deep_link: Mapped[str | None] = mapped_column(String(512), nullable=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(String(512), nullable=False)
    delivered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class HarmonyRecommendation(Base):
    __tablename__ = 'harmony_recommendations'
    __table_args__ = (UniqueConstraint('family_id', 'start_at', 'end_at', name='uq_harmony_recommendation_window'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    harmony_score: Mapped[float] = mapped_column(nullable=False)
    available_members: Mapped[int] = mapped_column(Integer, nullable=False)
    total_members: Mapped[int] = mapped_column(Integer, nullable=False)
    timezones_json: Mapped[str] = mapped_column(Text, nullable=False, default='[]')
    conflicts_json: Mapped[str] = mapped_column(Text, nullable=False, default='[]')
    explanation_json: Mapped[str] = mapped_column(Text, nullable=False, default='[]')
    prediction_summary_json: Mapped[str] = mapped_column(Text, nullable=False, default='[]')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SchedulingProposal(Base):
    __tablename__ = 'scheduling_proposals'
    __table_args__ = (UniqueConstraint('recommendation_id', 'proposer_id', name='uq_scheduling_proposal_proposer'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False, index=True)
    recommendation_id: Mapped[int] = mapped_column(ForeignKey('harmony_recommendations.id'), nullable=False)
    proposer_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default='PROPOSED', server_default='PROPOSED')
    invalid_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ProposalResponse(Base):
    __tablename__ = 'proposal_responses'
    __table_args__ = (UniqueConstraint('proposal_id', 'user_id', name='uq_proposal_response_user'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey('scheduling_proposals.id'), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    response: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    preferred_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class FamilyCall(Base):
    __tablename__ = 'family_calls'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False, index=True)
    room_name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    initiated_by: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default='ACTIVE', server_default='ACTIVE')
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    room_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class FamilyCallParticipant(Base):
    __tablename__ = 'family_call_participants'
    __table_args__ = (UniqueConstraint('call_id', 'user_id', name='uq_family_call_participant'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    call_id: Mapped[int] = mapped_column(ForeignKey('family_calls.id'), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LiveLocation(Base):
    __tablename__ = 'live_locations'
    __table_args__ = (
        UniqueConstraint('user_id', name='uq_live_location_user'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False, index=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False, index=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_sharing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false', index=True)
    last_updated: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
