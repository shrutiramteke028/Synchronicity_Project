"""add live location sharing
Revision ID: 0012_live_location_sharing
Revises: 0011_daily_family_calls
"""
from alembic import op
import sqlalchemy as sa

revision = '0012_live_location_sharing'
down_revision = '0011_daily_family_calls'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'notification_preferences',
        sa.Column('location_sharing_updates', sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.create_table(
        'live_locations',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id'), nullable=False),
        sa.Column('latitude', sa.Float(), nullable=True),
        sa.Column('longitude', sa.Float(), nullable=True),
        sa.Column('is_sharing', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('last_updated', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', name='uq_live_location_user'),
    )
    op.create_index('ix_live_locations_user_id', 'live_locations', ['user_id'])
    op.create_index('ix_live_locations_family_id', 'live_locations', ['family_id'])
    op.create_index('ix_live_locations_is_sharing', 'live_locations', ['is_sharing'])


def downgrade() -> None:
    op.drop_index('ix_live_locations_is_sharing', table_name='live_locations')
    op.drop_index('ix_live_locations_family_id', table_name='live_locations')
    op.drop_index('ix_live_locations_user_id', table_name='live_locations')
    op.drop_table('live_locations')
    op.drop_column('notification_preferences', 'location_sharing_updates')
