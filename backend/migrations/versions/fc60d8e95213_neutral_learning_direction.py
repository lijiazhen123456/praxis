"""Use a neutral direction for new profiles; preserve existing personal settings."""

from alembic import op
import sqlalchemy as sa

revision = "fc60d8e95213"
down_revision = "fb5fc7d84112"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "user_profiles", "direction", schema="app", server_default=sa.text("'自主学习'")
    )


def downgrade():
    op.alter_column("user_profiles", "direction", schema="app", server_default=sa.text("'FDE'"))
