"""Guided personal career and exam plans."""
from alembic import op
from app.models.learning import LearningPlan, LearningSource
revision = "f82c94a51809"
down_revision = "e35b39c7128a"
branch_labels = None
depends_on = None

def upgrade():
    for model in (LearningPlan, LearningSource):
        model.__table__.create(op.get_bind())
        table = model.__tablename__
        op.execute(f"ALTER TABLE app.{table} ENABLE ROW LEVEL SECURITY")
        predicate = ("workspace_id = nullif(current_setting('praxis.workspace_id', true), '')::uuid "
                     "OR current_setting('praxis.background', true) = 'on'")
        op.execute(f"CREATE POLICY workspace_scope ON app.{table} USING ({predicate}) "
                   f"WITH CHECK ({predicate})")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON app.{table} TO praxis_app")
        op.create_table_comment(table, "个人引导成长计划" if table == "learning_plans"
                                else "成长计划导入资料与原文", schema="app")

def downgrade():
    op.drop_table("learning_sources", schema="app")
    op.drop_table("learning_plans", schema="app")
