"""store preferred time in proposal feedback

Revision ID: 0010_proposal_preferred_time
Revises: 0009_step12_notifications_scheduling
"""

from alembic import op
import sqlalchemy as sa

revision = '0010_proposal_preferred_time'
down_revision = '0009_step12_notifications_scheduling'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('proposal_responses', sa.Column('preferred_time', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('proposal_responses', 'preferred_time')
