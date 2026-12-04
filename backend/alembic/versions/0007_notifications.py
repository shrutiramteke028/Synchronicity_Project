"""add FCM devices and notification preferences

Revision ID: 0007_notifications
Revises: 0006_availability_history
"""

from alembic import op
import sqlalchemy as sa

revision = '0007_notifications'
down_revision = '0006_availability_history'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'device_tokens',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('device_token', sa.String(length=512), nullable=False),
        sa.Column('device_platform', sa.String(length=32), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint('device_token', name='uq_device_token'),
    )
    op.create_index('ix_device_tokens_user_id', 'device_tokens', ['user_id'])
    op.create_table(
        'notification_preferences',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('availability_updates', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('emergency_busy_alerts', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('family_invitations', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('family_membership_updates', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('ai_prediction_suggestions', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', name='uq_notification_preferences_user'),
    )
    op.create_index('ix_notification_preferences_user_id', 'notification_preferences', ['user_id'])
    op.create_table(
        'notification_history',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id'), nullable=True),
        sa.Column('event_type', sa.String(length=64), nullable=False),
        sa.Column('category', sa.String(length=64), nullable=False),
        sa.Column('entity_id', sa.String(length=128), nullable=True),
        sa.Column('deep_link', sa.String(length=512), nullable=True),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('body', sa.String(length=512), nullable=False),
        sa.Column('delivered', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_notification_history_user_id', 'notification_history', ['user_id'])
    op.create_index('ix_notification_history_family_id', 'notification_history', ['family_id'])


def downgrade() -> None:
    op.drop_index('ix_notification_history_family_id', table_name='notification_history')
    op.drop_index('ix_notification_history_user_id', table_name='notification_history')
    op.drop_table('notification_history')
    op.drop_index('ix_notification_preferences_user_id', table_name='notification_preferences')
    op.drop_table('notification_preferences')
    op.drop_index('ix_device_tokens_user_id', table_name='device_tokens')
    op.drop_table('device_tokens')
