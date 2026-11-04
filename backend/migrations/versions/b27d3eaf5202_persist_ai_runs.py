"""Persist AI run history, drafts, usage and budget reservations.

Frozen PostgreSQL DDL; independent of future model changes.
"""
from alembic import op

revision = "b27d3eaf5202"
down_revision = "a16c2d9e4101"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(SQL)
    op.create_index("ix_ai_runs_space_created", "ai_runs", ["workspace_id", "created_at"], schema="app")
    op.create_index("ix_ai_runs_status_created", "ai_runs", ["status", "created_at"], schema="app")


def downgrade():
    op.drop_table("ai_runs", schema="app")


SQL = """

CREATE TABLE app.ai_runs (
	workspace_id UUID NOT NULL, 
	actor_id UUID NOT NULL, 
	request_id UUID NOT NULL, 
	payload_hash VARCHAR(64) NOT NULL, 
	input JSONB NOT NULL, 
	model VARCHAR(200) NOT NULL, 
	provider_url VARCHAR(500) NOT NULL, 
	prompt_version VARCHAR(80) NOT NULL, 
	prompt_hash VARCHAR(64) NOT NULL, 
	prompt_text TEXT NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	budget_day DATE NOT NULL, 
	reserved_tokens INTEGER NOT NULL, 
	charged_tokens INTEGER NOT NULL, 
	max_output_tokens INTEGER NOT NULL, 
	usage JSONB, 
	pricing JSONB NOT NULL, 
	estimated_cost VARCHAR(80), 
	elapsed_ms INTEGER, 
	error_code VARCHAR(80), 
	error_message VARCHAR(500), 
	result JSONB, 
	draft JSONB, 
	goal_id UUID, 
	confirmation JSONB, 
	lease_token UUID, 
	started_at TIMESTAMP WITH TIME ZONE, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	version INTEGER DEFAULT 1 NOT NULL, 
	CONSTRAINT pk_ai_runs PRIMARY KEY (id), 
	CONSTRAINT uq_ai_runs_request UNIQUE (workspace_id, request_id), 
	CONSTRAINT ck_ai_runs_status_valid CHECK (status IN ('queued','running','ready','confirmed','failed','unknown','cancelled')), 
	CONSTRAINT ck_ai_runs_tokens_valid CHECK (reserved_tokens > 0 AND charged_tokens >= 0), 
	CONSTRAINT fk_ai_runs_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES app.workspaces (id), 
	CONSTRAINT fk_ai_runs_actor_id_users FOREIGN KEY(actor_id) REFERENCES app.users (id)
)


"""
