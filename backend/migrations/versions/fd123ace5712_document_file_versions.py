"""Stage document versions and switch the live file after successful parsing."""

import sqlalchemy as sa
from alembic import op

revision = "fd123ace5712"
down_revision = "fd123ace5711"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "documents", sa.Column("file_revision", sa.Integer(), nullable=False, server_default="1"),
        schema="app",
    )
    op.create_table(
        "document_file_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("based_on", sa.Integer()),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("app.users.id")),
        sa.Column("original_filename", sa.String(255)),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("object_key", sa.String(300)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.ForeignKeyConstraint(["workspace_id", "document_id"], ["app.documents.workspace_id", "app.documents.id"]),
        sa.UniqueConstraint("workspace_id", "document_id", "revision", name="uq_document_file_revision"),
        sa.UniqueConstraint("workspace_id", "document_id", "id", name="uq_document_file_scope"),
        schema="app",
    )
    op.execute("ALTER TABLE app.document_file_versions ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY workspace_scope ON app.document_file_versions
        USING (workspace_id = nullif(current_setting('praxis.workspace_id', true), '')::uuid
               OR current_setting('praxis.background', true) = 'on')
    """)
    op.execute("GRANT SELECT, INSERT, UPDATE ON app.document_file_versions TO praxis_app")
    op.add_column("jobs", sa.Column("file_version_id", sa.Uuid()), schema="app")
    op.create_foreign_key(
        "fk_jobs_document_file_version", "jobs", "document_file_versions",
        ["workspace_id", "document_id", "file_version_id"], ["workspace_id", "document_id", "id"],
        source_schema="app", referent_schema="app",
    )


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM app.document_file_versions) THEN
                RAISE EXCEPTION 'Document history exists; restore a verified pre-upgrade backup';
            END IF;
        END $$
    """)
    op.drop_constraint("fk_jobs_document_file_version", "jobs", schema="app")
    op.drop_column("jobs", "file_version_id", schema="app")
    op.drop_table("document_file_versions", schema="app")
    op.drop_column("documents", "file_revision", schema="app")
