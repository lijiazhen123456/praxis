"""Persist travel learning without storing recordings."""

from alembic import op
from app.models.travel import TravelState

revision = "fb5fc7d84112"
down_revision = "fa4eb6c73011"
branch_labels = None
depends_on = None


def upgrade():
    TravelState.__table__.create(op.get_bind())
    predicate = "workspace_id = nullif(current_setting('praxis.workspace_id', true), '')::uuid OR current_setting('praxis.background', true) = 'on'"
    op.execute("ALTER TABLE app.travel_states ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY workspace_scope ON app.travel_states USING ({predicate}) WITH CHECK ({predicate})"
    )
    op.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON app.travel_states TO praxis_app")


def downgrade():
    op.drop_table("travel_states", schema="app")
