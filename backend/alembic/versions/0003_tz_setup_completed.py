"""add explicit timezone setup completion state

Revision ID: 0003_tz_setup_completed
Revises: 0002_add_user_availability
Create Date: 2026-09-30
"""

from alembic import op
import sqlalchemy as sa


revision = '0003_tz_setup_completed'
down_revision = '0002_add_user_availability'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column(
            'timezone_setup_completed',
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column('users', 'timezone_setup_completed')
