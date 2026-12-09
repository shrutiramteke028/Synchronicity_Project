"""restore the already-applied detected timezone migration history

Revision ID: 0013_detected_timezone
Revises: 0012_live_location_sharing

The schema changes associated with detected timezone were already applied to the
existing database. This revision restores Alembic history only and intentionally
performs no schema operations.
"""
revision = '0013_detected_timezone'
down_revision = '0012_live_location_sharing'
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
