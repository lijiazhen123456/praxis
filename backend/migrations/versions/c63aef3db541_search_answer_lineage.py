"""Record which answer a follow-up search refers to."""

import sqlalchemy as sa
from alembic import op

revision = "c63aef3db541"
down_revision = "a72c83f40707"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "search_runs",
        sa.Column("previous_answer_id", sa.Uuid(), nullable=True, comment="追问所引用的上一轮回答"),
        schema="app",
    )
    op.create_foreign_key(
        "fk_search_runs_previous_answer_id_ai_runs",
        "search_runs", "ai_runs", ["previous_answer_id"], ["id"],
        source_schema="app", referent_schema="app", ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint("fk_search_runs_previous_answer_id_ai_runs", "search_runs", schema="app")
    op.drop_column("search_runs", "previous_answer_id", schema="app")
