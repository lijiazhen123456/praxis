"""Account sessions, team invitations and workspace row policies."""

import sqlalchemy as sa
from alembic import op

from app.models.access import AuthSession, Invitation

revision = "b41ad92c780e"
down_revision = "c63aef3db541"
branch_labels = None
depends_on = None

TABLES = (
    "goals", "tasks", "projects", "task_transitions", "task_dependencies",
    "weekly_plans", "plan_revisions", "plan_items", "study_sessions", "artifact_versions",
    "evidence", "task_acceptances", "goal_skills", "custom_skills", "ratings",
    "documents", "chunks", "jobs", "reviews", "evaluations",
    "ai_runs", "ai_draft_confirmations", "embedding_runs", "chunk_embeddings", "search_runs",
)


def upgrade():
    op.add_column("users", sa.Column("password_hash", sa.String(160)), schema="app")
    op.drop_constraint("uq_workspaces_personal_owner_id", "workspaces", schema="app")
    op.create_index("ix_workspaces_personal_owner_id", "workspaces", ["personal_owner_id"], schema="app")
    for model in (AuthSession, Invitation):
        model.__table__.create(op.get_bind())
    predicate = (
        "workspace_id = nullif(current_setting('praxis.workspace_id', true), '')::uuid "
        "OR current_setting('praxis.background', true) = 'on'"
    )
    for table in TABLES:
        op.execute(f"ALTER TABLE app.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY workspace_scope ON app.{table} USING ({predicate}) WITH CHECK ({predicate})")


def downgrade():
    op.create_unique_constraint("uq_workspaces_personal_owner_id", "workspaces", ["personal_owner_id"], schema="app")
    for table in TABLES:
        op.execute(f"DROP POLICY workspace_scope ON app.{table}")
        op.execute(f"ALTER TABLE app.{table} DISABLE ROW LEVEL SECURITY")
    for model in (Invitation, AuthSession):
        model.__table__.drop(op.get_bind())
    op.drop_index("ix_workspaces_personal_owner_id", table_name="workspaces", schema="app")
    op.drop_column("users", "password_hash", schema="app")
