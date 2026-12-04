"""add persisted user availability

Revision ID: 0002_add_user_availability
Revises: 0001_initial_core_entities
Create Date: 2026-09-27
"""

from alembic import op
import sqlalchemy as sa


revision = '0002_add_user_availability'
down_revision = '0001_initial_core_entities'
branch_labels = None
depends_on = None


def upgrade() -> None:
    availability_status = sa.Enum(
        'AVAILABLE',
        'MAYBE',
        'BUSY',
        name='availabilitystatus',
    )
    bind = op.get_bind()
    availability_status.create(bind, checkfirst=True)
    op.add_column(
        'users',
        sa.Column(
            'availability',
            availability_status,
            server_default='AVAILABLE',
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column('users', 'availability')
    sa.Enum(
        'AVAILABLE',
        'MAYBE',
        'BUSY',
        name='availabilitystatus',
    ).drop(op.get_bind(), checkfirst=True)
