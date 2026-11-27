"""Personal recruitment board and refresh jobs."""

from alembic import op
from app.models.recruitment import RecruitmentProfile, RecruitmentJob, RecruitmentRefresh

revision = "fa4eb6c73011"
down_revision = "f93da5b62910"
branch_labels = None
depends_on = None


def upgrade():
    for model in (RecruitmentProfile, RecruitmentJob, RecruitmentRefresh):
        model.__table__.create(op.get_bind())
        name = model.__tablename__
        predicate = "workspace_id = nullif(current_setting('praxis.workspace_id', true), '')::uuid OR current_setting('praxis.background', true) = 'on'"
        op.execute(f"ALTER TABLE app.{name} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY workspace_scope ON app.{name} USING ({predicate}) WITH CHECK ({predicate})"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON app.{name} TO praxis_app")


def downgrade():
    for name in ("recruitment_refreshes", "recruitment_jobs", "recruitment_profiles"):
        op.drop_table(name, schema="app")
