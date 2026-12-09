from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class ChildProfile(Base):
    __tablename__ = 'child_profiles'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id', ondelete='CASCADE'), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    additional_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ChildRoutine(Base):
    __tablename__ = 'child_routines'
    __table_args__ = (
        CheckConstraint('start_minute >= 0 AND start_minute < 1440', name='ck_child_routine_start_minute'),
        CheckConstraint('end_minute IS NULL OR (end_minute > start_minute AND end_minute <= 1440)', name='ck_child_routine_end_minute'),
        CheckConstraint('weekdays_mask > 0 AND weekdays_mask <= 127', name='ck_child_routine_weekdays_mask'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey('child_profiles.id', ondelete='CASCADE'), nullable=False, index=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id', ondelete='CASCADE'), nullable=False, index=True)
    activity_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default='OTHER')
    start_minute: Mapped[int] = mapped_column(Integer, nullable=False)
    end_minute: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weekdays_mask: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ChildRoutineOccurrence(Base):
    __tablename__ = 'child_routine_occurrences'
    __table_args__ = (
        UniqueConstraint('child_id', 'routine_id', 'activity_date', name='uq_child_routine_occurrence'),
        CheckConstraint('start_minute >= 0 AND start_minute < 1440', name='ck_child_occurrence_start_minute'),
        CheckConstraint('end_minute IS NULL OR (end_minute > start_minute AND end_minute <= 1440)', name='ck_child_occurrence_end_minute'),
        CheckConstraint("status IS NULL OR status IN ('COMPLETED', 'PARTIALLY_COMPLETED', 'NOT_COMPLETED')", name='ck_child_occurrence_status'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey('child_profiles.id', ondelete='CASCADE'), nullable=False, index=True)
    routine_id: Mapped[int | None] = mapped_column(ForeignKey('child_routines.id', ondelete='SET NULL'), nullable=True, index=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id', ondelete='CASCADE'), nullable=False, index=True)
    activity_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    activity_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    start_minute: Mapped[int] = mapped_column(Integer, nullable=False)
    end_minute: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    schedule_overridden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    updated_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ChildIncident(Base):
    __tablename__ = 'child_incidents'
    __table_args__ = (
        CheckConstraint("category IN ('INJURY', 'ILLNESS', 'ACCIDENT', 'SCHOOL_EMERGENCY', 'OTHER')", name='ck_child_incident_category'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey('child_profiles.id', ondelete='RESTRICT'), nullable=False, index=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id', ondelete='CASCADE'), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), nullable=False)
    reported_by: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)


class ChildWeeklyReport(Base):
    __tablename__ = 'child_weekly_reports'
    __table_args__ = (UniqueConstraint('child_id', 'week_start', name='uq_child_weekly_report_child_week'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey('child_profiles.id', ondelete='CASCADE'), nullable=False, index=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id', ondelete='CASCADE'), nullable=False, index=True)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    week_end: Mapped[date] = mapped_column(Date, nullable=False)
    total_scheduled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    partially_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    not_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    not_reported: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_percent: Mapped[float | None] = mapped_column(nullable=True)
    reporting_coverage_percent: Mapped[float | None] = mapped_column(nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    data_snapshot: Mapped[str] = mapped_column(Text, nullable=False, default='{}')


class ChildReminderDelivery(Base):
    __tablename__ = 'child_reminder_deliveries'
    __table_args__ = (UniqueConstraint('family_id', 'reminder_date', name='uq_child_reminder_family_date'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id', ondelete='CASCADE'), nullable=False, index=True)
    reminder_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ChildRoutineScheduleOverride(Base):
    __tablename__ = 'child_routine_schedule_overrides'
    __table_args__ = (UniqueConstraint('occurrence_id', name='uq_child_routine_schedule_override_occurrence'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    occurrence_id: Mapped[int] = mapped_column(ForeignKey('child_routine_occurrences.id', ondelete='CASCADE'), nullable=False, index=True)
    child_id: Mapped[int] = mapped_column(ForeignKey('child_profiles.id', ondelete='CASCADE'), nullable=False, index=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id', ondelete='CASCADE'), nullable=False, index=True)
    activity_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    start_minute: Mapped[int] = mapped_column(Integer, nullable=False)
    end_minute: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
