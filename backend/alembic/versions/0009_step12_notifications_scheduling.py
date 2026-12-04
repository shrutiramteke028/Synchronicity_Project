"""add notification read state and scheduling proposal persistence

Revision ID: 0009_step12_notifications_scheduling
Revises: 0008_one_family_per_user
"""

from alembic import op
import sqlalchemy as sa


revision = '0009_step12_notifications_scheduling'
down_revision = '0008_one_family_per_user'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('notification_history', sa.Column('is_read', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table(
        'harmony_recommendations',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id'), nullable=False),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('start_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('end_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('harmony_score', sa.Float(), nullable=False),
        sa.Column('available_members', sa.Integer(), nullable=False),
        sa.Column('total_members', sa.Integer(), nullable=False),
        sa.Column('timezones_json', sa.Text(), nullable=False),
        sa.Column('conflicts_json', sa.Text(), nullable=False),
        sa.Column('explanation_json', sa.Text(), nullable=False),
        sa.Column('prediction_summary_json', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('family_id', 'start_at', 'end_at', name='uq_harmony_recommendation_window'),
    )
    op.create_index('ix_harmony_recommendations_family_id', 'harmony_recommendations', ['family_id'])
    op.create_table(
        'scheduling_proposals',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id'), nullable=False),
        sa.Column('recommendation_id', sa.Integer(), sa.ForeignKey('harmony_recommendations.id'), nullable=False),
        sa.Column('proposer_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('status', sa.String(length=24), server_default='PROPOSED', nullable=False),
        sa.Column('invalid_reason', sa.String(length=512), nullable=True),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('recommendation_id', 'proposer_id', name='uq_scheduling_proposal_proposer'),
    )
    op.create_index('ix_scheduling_proposals_family_id', 'scheduling_proposals', ['family_id'])
    op.create_table(
        'proposal_responses',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('proposal_id', sa.Integer(), sa.ForeignKey('scheduling_proposals.id'), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('response', sa.String(length=16), nullable=False),
        sa.Column('reason', sa.String(length=512), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('proposal_id', 'user_id', name='uq_proposal_response_user'),
    )
    op.create_index('ix_proposal_responses_proposal_id', 'proposal_responses', ['proposal_id'])


def downgrade() -> None:
    op.drop_index('ix_proposal_responses_proposal_id', table_name='proposal_responses')
    op.drop_table('proposal_responses')
    op.drop_index('ix_scheduling_proposals_family_id', table_name='scheduling_proposals')
    op.drop_table('scheduling_proposals')
    op.drop_index('ix_harmony_recommendations_family_id', table_name='harmony_recommendations')
    op.drop_table('harmony_recommendations')
    op.drop_column('notification_history', 'is_read')
