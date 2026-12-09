"""store temporary child routine overrides separately

Revision ID: 0015_child_schedule_overrides
Revises: 0014_child_weekly_reports
"""
from alembic import op
import sqlalchemy as sa

revision = '0015_child_schedule_overrides'
down_revision = '0014_child_weekly_reports'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'child_routine_schedule_overrides',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('occurrence_id', sa.Integer(), sa.ForeignKey('child_routine_occurrences.id', ondelete='CASCADE'), nullable=False),
        sa.Column('child_id', sa.Integer(), sa.ForeignKey('child_profiles.id', ondelete='CASCADE'), nullable=False),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id', ondelete='CASCADE'), nullable=False),
        sa.Column('activity_name', sa.String(120), nullable=False),
        sa.Column('category', sa.String(32), nullable=False),
        sa.Column('start_minute', sa.Integer(), nullable=False),
        sa.Column('end_minute', sa.Integer(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('updated_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('occurrence_id', name='uq_child_routine_schedule_override_occurrence'),
        sa.CheckConstraint('start_minute >= 0 AND start_minute < 1440', name='ck_child_schedule_override_start'),
        sa.CheckConstraint('end_minute IS NULL OR (end_minute > start_minute AND end_minute <= 1440)', name='ck_child_schedule_override_end'),
    )
    op.create_index('ix_child_routine_schedule_overrides_occurrence_id', 'child_routine_schedule_overrides', ['occurrence_id'])
    op.create_index('ix_child_routine_schedule_overrides_child_id', 'child_routine_schedule_overrides', ['child_id'])
    op.create_index('ix_child_routine_schedule_overrides_family_id', 'child_routine_schedule_overrides', ['family_id'])


def downgrade() -> None:
    op.drop_index('ix_child_routine_schedule_overrides_family_id', table_name='child_routine_schedule_overrides')
    op.drop_index('ix_child_routine_schedule_overrides_child_id', table_name='child_routine_schedule_overrides')
    op.drop_index('ix_child_routine_schedule_overrides_occurrence_id', table_name='child_routine_schedule_overrides')
    op.drop_table('child_routine_schedule_overrides')
