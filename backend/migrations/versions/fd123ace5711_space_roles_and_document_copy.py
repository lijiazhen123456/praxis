"""Support read-only members and record document copy provenance."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "fd123ace5711"
down_revision = "fd123ace5710"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(op.f("ck_memberships_role_valid"), "memberships", schema="app")
    op.create_check_constraint(
        op.f("ck_memberships_role_valid"),
        "memberships",
        "role IN ('owner', 'member', 'viewer')",
        schema="app",
    )
    op.add_column(
        "workspace_invitations",
        sa.Column("role", sa.String(20), nullable=False, server_default="member"),
        schema="app",
    )
    op.create_check_constraint(
        op.f("ck_workspace_invitations_role_valid"),
        "workspace_invitations",
        "role IN ('member', 'viewer')",
        schema="app",
    )
    op.add_column("documents", sa.Column("copy_origin", postgresql.JSONB()), schema="app")


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM app.memberships WHERE role = 'viewer')
            OR EXISTS (SELECT 1 FROM app.workspace_invitations WHERE role = 'viewer') THEN
                RAISE EXCEPTION 'Remove read-only memberships and invitations before downgrade';
            END IF;
        END $$
    """)
    op.drop_column("documents", "copy_origin", schema="app")
    op.drop_constraint(
        op.f("ck_workspace_invitations_role_valid"), "workspace_invitations", schema="app"
    )
    op.drop_column("workspace_invitations", "role", schema="app")
    op.drop_constraint(op.f("ck_memberships_role_valid"), "memberships", schema="app")
    op.create_check_constraint(
        op.f("ck_memberships_role_valid"),
        "memberships",
        "role IN ('owner', 'member')",
        schema="app",
    )
