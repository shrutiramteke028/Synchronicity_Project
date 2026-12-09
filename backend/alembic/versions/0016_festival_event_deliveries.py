"""persist per-recipient festival notification claims and retries

Revision ID: 0016_festival_event_deliveries
Revises: 0015_child_schedule_overrides
"""
from alembic import op
import sqlalchemy as sa

revision = '0016_festival_event_deliveries'
down_revision = '0015_child_schedule_overrides'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'festival_event_deliveries',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event_key', sa.String(64), nullable=False),
        sa.Column('event_date', sa.Date(), nullable=False),
        sa.Column('status', sa.String(16), nullable=False, server_default='pending'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('claimed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('user_id', 'event_key', 'event_date', name='uq_festival_delivery_user_event'),
        sa.CheckConstraint(
            "status IN ('pending', 'sending', 'retry', 'delivered')",
            name='ck_festival_event_delivery_status',
        ),
    )
    op.create_index('ix_festival_event_deliveries_family_id', 'festival_event_deliveries', ['family_id'])
    op.create_index('ix_festival_event_deliveries_user_id', 'festival_event_deliveries', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_festival_event_deliveries_user_id', table_name='festival_event_deliveries')
    op.drop_index('ix_festival_event_deliveries_family_id', table_name='festival_event_deliveries')
    op.drop_table('festival_event_deliveries')
