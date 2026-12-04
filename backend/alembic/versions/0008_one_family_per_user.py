"""enforce one family membership per user

Revision ID: 0008_one_family_per_user
Revises: 0007_notifications
"""

from alembic import op
import sqlalchemy as sa


revision = '0008_one_family_per_user'
down_revision = '0007_notifications'
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    duplicates = bind.execute(
        sa.text(
            """
            SELECT user_id, COUNT(*) AS membership_count
            FROM family_members
            GROUP BY user_id
            HAVING COUNT(*) > 1
            """
        )
    ).all()
    if duplicates:
        users = ', '.join(str(row.user_id) for row in duplicates)
        raise RuntimeError(
            'Cannot enforce one-family-per-user: duplicate memberships exist '
            f'for user IDs {users}. Resolve them explicitly before rerunning migration.'
        )

    op.create_unique_constraint(
        'uq_family_member_user',
        'family_members',
        ['user_id'],
    )


def downgrade() -> None:
    op.drop_constraint('uq_family_member_user', 'family_members', type_='unique')
