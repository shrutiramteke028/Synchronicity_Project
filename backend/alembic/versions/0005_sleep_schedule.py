"""add per-user sleep schedule preferences

Revision ID: 0005_sleep_schedule
Revises: 0004_google_calendar
Create Date: 2026-11-08
"""

from alembic import op
import sqlalchemy as sa


revision = '0005_sleep_schedule'
down_revision = '0004_google_calendar'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('sleep_start_minutes', sa.Integer(), nullable=True))
    op.add_column('users', sa.Column('sleep_end_minutes', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'sleep_end_minutes')
    op.drop_column('users', 'sleep_start_minutes')
