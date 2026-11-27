"""Align learning table comments on databases already upgraded to the first revision."""
from alembic import op
from app.models.learning import LearningPlan, LearningSource
revision = "f93da5b62910"
down_revision = "f82c94a51809"
branch_labels = None
depends_on = None

def upgrade():
    for model in (LearningPlan, LearningSource):
        table=model.__table__
        op.create_table_comment(table.name,table.comment,schema="app")
        for column in table.columns:
            if column.comment:
                op.alter_column(table.name,column.name,comment=column.comment,schema="app")

def downgrade():
    op.create_table_comment("learning_plans","个人引导成长计划",schema="app")
    op.create_table_comment("learning_sources","成长计划导入资料与原文",schema="app")
