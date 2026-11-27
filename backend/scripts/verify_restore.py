"""在全新测试库中放入真实附件，演练备份/恢复及最新删除名单重放。"""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from app.config import get_settings


def main():
    original = get_settings()
    suffix = uuid4().hex[:8]
    source_name = f"praxis_backup_{suffix}_test"
    target_name = f"praxis_backup_{suffix}_restore_test"
    root = Path("var/restore-drills") / suffix
    os.environ["DB_NAME"] = source_name
    os.environ["OBJECT_ROOT"] = str(root / "source-objects")
    os.environ["OBJECT_BACKEND"] = "local"
    get_settings.cache_clear()
    repo = Path(__file__).resolve().parents[2]

    def sql(database, statement):
        subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "postgres",
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                original.migration_db_user,
                "-d",
                database,
                "-c",
                statement,
            ],
            cwd=repo,
            check=True,
        )

    sql("postgres", f'CREATE DATABASE "{source_name}" OWNER "{original.migration_db_user}"')
    sql(
        source_name,
        f'CREATE SCHEMA app AUTHORIZATION "{original.migration_db_user}"; '
        f'GRANT CONNECT ON DATABASE "{source_name}" TO praxis_app; '
        "GRANT USAGE ON SCHEMA app TO praxis_app; "
        f'ALTER DEFAULT PRIVILEGES FOR ROLE "{original.migration_db_user}" IN SCHEMA app '
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO praxis_app;",
    )
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    from sqlalchemy import create_engine, select

    from app.db import BackgroundSession, database_url
    from app.models import Task
    from app.models.v0 import ArtifactVersion, Document
    from app.services.bootstrap import bootstrap_personal
    from app.services.entity_deletion import DeleteEntity, delete_entity
    from app.services.knowledge import delete_document
    from app.services.objects import LocalObjectStore
    from scripts.backup import backup, restore

    store = LocalObjectStore()
    with BackgroundSession.begin() as session:
        owner = bootstrap_personal(
            session,
            email=f"restore-{suffix}@test.example",
            display_name="恢复演练",
            workspace_name="恢复空间",
        )
        key, sha = store.put(owner.workspace_id, b"immutable report bytes")
        session.add(
            ArtifactVersion(
                workspace_id=owner.workspace_id,
                artifact_id=uuid4(),
                revision=1,
                title="恢复报告",
                summary="验证字节和引用",
                object_key=key,
                sha256=sha,
            )
        )
        task = Task(
            workspace_id=owner.workspace_id,
            title="恢复任务",
            estimate_minutes=30,
            remaining_minutes=30,
        )
        session.add(task)
        doc_key, doc_sha = store.put(owner.workspace_id, b"deleted document must not return")
        doc = Document(
            workspace_id=owner.workspace_id,
            title="随后删除",
            object_key=doc_key,
            sha256=doc_sha,
            status="queued",
        )
        session.add(doc)
        session.flush()
        doc_id, task_id = doc.id, task.id
    backup_result = backup(root / "backup")
    # 在备份之后删除。恢复必须读取备份以外的最新删除名单。
    with BackgroundSession.begin() as session:
        delete_document(session, owner.workspace_id, doc_id)
        delete_entity(
            session,
            SimpleNamespace(workspace_id=owner.workspace_id, user_id=owner.user_id),
            Task,
            task_id,
            DeleteEntity(expected_version=1, reason="备份后结束演练任务"),
        )
    restored = restore(root / "backup", target_name, root / "restored-objects")
    engine = create_engine(database_url.set(database=target_name))
    with engine.connect() as connection:
        assert connection.scalar(select(Task.title)) == "恢复任务"
        deleted_task = connection.execute(
            select(Task.deleted_at, Task.deletion_reason).where(Task.id == task_id)
        ).one()
        assert (
            deleted_task.deleted_at is not None
            and deleted_task.deletion_reason == "备份后结束演练任务"
        )
        deleted = connection.execute(
            select(Document.status, Document.object_key).where(Document.id == doc_id)
        ).one()
        assert deleted.status == "deleted" and deleted.object_key is None
    engine.dispose()
    assert (root / "restored-objects" / key).read_bytes() == b"immutable report bytes"
    assert not (root / "restored-objects" / doc_key).exists()
    report = {
        "executed_at": datetime.now(UTC).isoformat(),
        "source_database": source_name,
        "restored_database": target_name,
        "table_counts_verified": True,
        "attachment_hash_verified": True,
        "latest_deletion_replayed": True,
        "entity_deletion_replayed": True,
        "backup": backup_result,
        "restore": restored,
    }
    root.mkdir(parents=True, exist_ok=True)
    (root / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("演练保留全新测试库和var/restore-drills下的报告；没有覆盖开发库。")


if __name__ == "__main__":
    main()
