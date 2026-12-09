"""persist child weekly reports and family reminder deliveries

Revision ID: 0014_child_weekly_reports
Revises: 0013_child_routine_management
"""
from alembic import op
import sqlalchemy as sa

revision = '0014_child_weekly_reports'
down_revision = '0013_child_routine_management'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('families', sa.Column('timezone', sa.String(64), nullable=False, server_default='UTC'))
    op.create_table(
        'child_weekly_reports',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('child_id', sa.Integer(), sa.ForeignKey('child_profiles.id', ondelete='CASCADE'), nullable=False),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id', ondelete='CASCADE'), nullable=False),
        sa.Column('week_start', sa.Date(), nullable=False),
        sa.Column('week_end', sa.Date(), nullable=False),
        sa.Column('total_scheduled', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('completed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('partially_completed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('not_completed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('not_reported', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('completion_percent', sa.Float(), nullable=True),
        sa.Column('reporting_coverage_percent', sa.Float(), nullable=True),
        sa.Column('generated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('data_snapshot', sa.Text(), nullable=False, server_default='{}'),
        sa.UniqueConstraint('child_id', 'week_start', name='uq_child_weekly_report_child_week'),
    )
    op.create_index('ix_child_weekly_reports_child_id', 'child_weekly_reports', ['child_id'])
    op.create_index('ix_child_weekly_reports_family_id', 'child_weekly_reports', ['family_id'])
    op.create_table(
        'child_reminder_deliveries',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('family_id', sa.Integer(), sa.ForeignKey('families.id', ondelete='CASCADE'), nullable=False),
        sa.Column('reminder_date', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('family_id', 'reminder_date', name='uq_child_reminder_family_date'),
    )
    op.create_index('ix_child_reminder_deliveries_family_id', 'child_reminder_deliveries', ['family_id'])


def downgrade() -> None:
    op.drop_index('ix_child_reminder_deliveries_family_id', table_name='child_reminder_deliveries')
    op.drop_table('child_reminder_deliveries')
    op.drop_index('ix_child_weekly_reports_family_id', table_name='child_weekly_reports')
    op.drop_index('ix_child_weekly_reports_child_id', table_name='child_weekly_reports')
    op.drop_table('child_weekly_reports')
    op.drop_column('families', 'timezone')
