"""add historical availability observations

Revision ID: 0006_availability_history
Revises: 0005_sleep_schedule
Create Date: 2026-11-09
"""

from alembic import op
import sqlalchemy as sa


revision = '0006_availability_history'
down_revision = '0005_sleep_schedule'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'availability_history',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id'), nullable=False),
        sa.Column('observed_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('interval_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('interval_end', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('source', sa.String(length=32), nullable=False),
        sa.Column('timezone', sa.String(length=64), nullable=False),
        sa.Column('calendar_conflict', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('sleep_conflict', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('emergency_busy', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_index('ix_availability_history_user_id', 'availability_history', ['user_id'])
    op.create_index('ix_availability_history_family_id', 'availability_history', ['family_id'])


def downgrade() -> None:
    op.drop_index('ix_availability_history_family_id', table_name='availability_history')
    op.drop_index('ix_availability_history_user_id', table_name='availability_history')
    op.drop_table('availability_history')
