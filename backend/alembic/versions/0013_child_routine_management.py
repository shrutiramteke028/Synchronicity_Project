"""add children's routine management and incident reporting

Revision ID: 0013_child_routine_management
Revises: 0013_detected_timezone
"""
from alembic import op
import sqlalchemy as sa

revision = '0013_child_routine_management'
down_revision = '0013_detected_timezone'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'child_profiles',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('date_of_birth', sa.Date(), nullable=True),
        sa.Column('photo_url', sa.String(length=1024), nullable=True),
        sa.Column('additional_info', sa.Text(), nullable=True),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_child_profiles_family_id', 'child_profiles', ['family_id'])
    op.create_table(
        'child_routines',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('child_id', sa.Integer(), sa.ForeignKey('child_profiles.id', ondelete='CASCADE'), nullable=False),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id', ondelete='CASCADE'), nullable=False),
        sa.Column('activity_name', sa.String(length=120), nullable=False),
        sa.Column('category', sa.String(length=32), nullable=False, server_default='OTHER'),
        sa.Column('start_minute', sa.Integer(), nullable=False),
        sa.Column('end_minute', sa.Integer(), nullable=True),
        sa.Column('weekdays_mask', sa.Integer(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('start_minute >= 0 AND start_minute < 1440', name='ck_child_routine_start_minute'),
        sa.CheckConstraint('end_minute IS NULL OR (end_minute > start_minute AND end_minute <= 1440)', name='ck_child_routine_end_minute'),
        sa.CheckConstraint('weekdays_mask > 0 AND weekdays_mask <= 127', name='ck_child_routine_weekdays_mask'),
    )
    op.create_index('ix_child_routines_child_id', 'child_routines', ['child_id'])
    op.create_index('ix_child_routines_family_id', 'child_routines', ['family_id'])
    op.create_table(
        'child_routine_occurrences',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('child_id', sa.Integer(), sa.ForeignKey('child_profiles.id', ondelete='CASCADE'), nullable=False),
        sa.Column('routine_id', sa.Integer(), sa.ForeignKey('child_routines.id', ondelete='SET NULL'), nullable=True),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id', ondelete='CASCADE'), nullable=False),
        sa.Column('activity_date', sa.Date(), nullable=False),
        sa.Column('activity_name', sa.String(length=120), nullable=False),
        sa.Column('category', sa.String(length=32), nullable=False),
        sa.Column('start_minute', sa.Integer(), nullable=False),
        sa.Column('end_minute', sa.Integer(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=24), nullable=True),
        sa.Column('schedule_overridden', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('updated_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint('child_id', 'routine_id', 'activity_date', name='uq_child_routine_occurrence'),
        sa.CheckConstraint('start_minute >= 0 AND start_minute < 1440', name='ck_child_occurrence_start_minute'),
        sa.CheckConstraint('end_minute IS NULL OR (end_minute > start_minute AND end_minute <= 1440)', name='ck_child_occurrence_end_minute'),
        sa.CheckConstraint("status IS NULL OR status IN ('COMPLETED', 'PARTIALLY_COMPLETED', 'NOT_COMPLETED')", name='ck_child_occurrence_status'),
    )
    op.create_index('ix_child_routine_occurrences_child_id', 'child_routine_occurrences', ['child_id'])
    op.create_index('ix_child_routine_occurrences_routine_id', 'child_routine_occurrences', ['routine_id'])
    op.create_index('ix_child_routine_occurrences_family_id', 'child_routine_occurrences', ['family_id'])
    op.create_index('ix_child_routine_occurrences_activity_date', 'child_routine_occurrences', ['activity_date'])
    op.create_table(
        'child_incidents',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('child_id', sa.Integer(), sa.ForeignKey('child_profiles.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id', ondelete='CASCADE'), nullable=False),
        sa.Column('category', sa.String(length=32), nullable=False),
        sa.Column('description', sa.String(length=1000), nullable=False),
        sa.Column('reported_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("category IN ('INJURY', 'ILLNESS', 'ACCIDENT', 'SCHOOL_EMERGENCY', 'OTHER')", name='ck_child_incident_category'),
    )
    op.create_index('ix_child_incidents_child_id', 'child_incidents', ['child_id'])
    op.create_index('ix_child_incidents_family_id', 'child_incidents', ['family_id'])
    op.create_index('ix_child_incidents_created_at', 'child_incidents', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_child_incidents_created_at', table_name='child_incidents')
    op.drop_index('ix_child_incidents_family_id', table_name='child_incidents')
    op.drop_index('ix_child_incidents_child_id', table_name='child_incidents')
    op.drop_table('child_incidents')
    op.drop_index('ix_child_routine_occurrences_activity_date', table_name='child_routine_occurrences')
    op.drop_index('ix_child_routine_occurrences_family_id', table_name='child_routine_occurrences')
    op.drop_index('ix_child_routine_occurrences_routine_id', table_name='child_routine_occurrences')
    op.drop_index('ix_child_routine_occurrences_child_id', table_name='child_routine_occurrences')
    op.drop_table('child_routine_occurrences')
    op.drop_index('ix_child_routines_family_id', table_name='child_routines')
    op.drop_index('ix_child_routines_child_id', table_name='child_routines')
    op.drop_table('child_routines')
    op.drop_index('ix_child_profiles_family_id', table_name='child_profiles')
    op.drop_table('child_profiles')
