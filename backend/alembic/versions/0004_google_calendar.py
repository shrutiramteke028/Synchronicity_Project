"""add optional Google Calendar connections and emergency override

Revision ID: 0004_google_calendar
Revises: 0003_tz_setup_completed
Create Date: 2026-10-04
"""

from alembic import op
import sqlalchemy as sa


revision = '0004_google_calendar'
down_revision = '0003_tz_setup_completed'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column('emergency_busy', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        'google_calendar_connections',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('google_account_identifier', sa.String(length=255), nullable=True),
        sa.Column('encrypted_refresh_token', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', name='uq_google_calendar_connection_user'),
    )


def downgrade() -> None:
    op.drop_table('google_calendar_connections')
    op.drop_column('users', 'emergency_busy')
