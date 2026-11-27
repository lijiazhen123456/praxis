"""Persist consented query embedding calls and budget usage."""

from alembic import op

revision = "f61b72e39606"
down_revision = "e50a61d28505"
branch_labels = None
depends_on = None

SQL = "\nCREATE TABLE app.search_runs (\n\tworkspace_id UUID NOT NULL, \n\tactor_id UUID NOT NULL, \n\trequest_id UUID NOT NULL, \n\tquery TEXT NOT NULL, \n\tconfig JSONB NOT NULL, \n\tstatus VARCHAR(20) NOT NULL, \n\tquery_vector JSONB, \n\tusage JSONB, \n\tcharged_tokens INTEGER NOT NULL, \n\terror VARCHAR(200), \n\tid UUID NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tversion INTEGER DEFAULT 1 NOT NULL, \n\tCONSTRAINT pk_search_runs PRIMARY KEY (id), \n\tCONSTRAINT uq_search_runs_request UNIQUE (workspace_id, request_id), \n\tCONSTRAINT fk_search_runs_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES app.workspaces (id), \n\tCONSTRAINT fk_search_runs_actor_id_users FOREIGN KEY(actor_id) REFERENCES app.users (id)\n)\n\n"
COMMENTS = {
    "actor_id": "执行操作的用户标识",
    "charged_tokens": "查询预算占用Token数；未知用量继续占用保守预留",
    "config": "Embedding模型与供应商配置快照，不含密钥",
    "created_at": "记录创建时间（带时区）",
    "error": "可展示的失败或结果未知说明",
    "id": "记录唯一标识（UUID）",
    "query": "用户同意外发的查询文字",
    "query_vector": "生成的查询向量，用于实时重查当前有效资料",
    "request_id": "客户端请求唯一标识，用于幂等控制",
    "status": "作业状态：queued、running、ready、failed或unknown",
    "updated_at": "记录最近更新时间（带时区）",
    "usage": "供应商返回的Token等用量（JSON）；为空表示未知",
    "version": "记录版本号，用于乐观并发控制",
    "workspace_id": "所属工作空间标识，用于数据隔离",
}


def upgrade():
    op.execute(SQL)
    op.create_table_comment(
        "search_runs", "自然语言检索查询向量作业：授权输入、模型配置与用量账本", schema="app"
    )
    for column, comment in COMMENTS.items():
        op.alter_column("search_runs", column, comment=comment, schema="app")


def downgrade():
    op.drop_table("search_runs", schema="app")
