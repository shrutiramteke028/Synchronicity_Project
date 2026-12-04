"""add Daily family call persistence

Revision ID: 0011_daily_family_calls
Revises: 0010_proposal_preferred_time
"""

from alembic import op
import sqlalchemy as sa

revision = '0011_daily_family_calls'
down_revision = '0010_proposal_preferred_time'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'family_calls',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id'), nullable=False),
        sa.Column('room_name', sa.String(length=128), nullable=False, unique=True),
        sa.Column('initiated_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('status', sa.String(length=16), server_default='ACTIVE', nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('room_expires_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_family_calls_family_id', 'family_calls', ['family_id'])
    op.create_table(
        'family_call_participants',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('call_id', sa.Integer(), sa.ForeignKey('family_calls.id'), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('left_at', sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint('call_id', 'user_id', name='uq_family_call_participant'),
    )
    op.create_index('ix_family_call_participants_call_id', 'family_call_participants', ['call_id'])


def downgrade() -> None:
    op.drop_index('ix_family_call_participants_call_id', table_name='family_call_participants')
    op.drop_table('family_call_participants')
    op.drop_index('ix_family_calls_family_id', table_name='family_calls')
    op.drop_table('family_calls')
