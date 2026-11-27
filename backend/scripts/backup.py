"""V0离线备份和新库恢复。必须先停止API/worker；不覆盖现有库或附件目录。"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, func, inspect, select, text, update

from app.config import get_settings
from app.db import database_url
from app.models import Base

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def docker(arguments, *, stdin=None, stdout=None):
    subprocess.run(
        ["docker", "compose", "exec", "-T", "postgres", *arguments],
        cwd=ROOT,
        stdin=stdin,
        stdout=stdout,
        check=True,
    )


def safe_db(name):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", name):
        raise ValueError("数据库名只能使用小写字母、数字和下划线")
    return name


def verify(directory):
    directory = Path(directory).resolve()
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["format"] != "praxis-backup-v1":
        raise ValueError("不支持的备份格式")
    paths = list(directory.rglob("*"))
    if any(path.is_symlink() for path in paths):
        raise ValueError("备份含符号链接，拒绝恢复")
    actual_files = {
        path.relative_to(directory).as_posix()
        for path in paths
        if path.is_file() and path.name != "manifest.json"
    }
    if actual_files != set(manifest["files"]):
        raise ValueError("备份文件清单与实际内容不一致")
    for name, expected in manifest["files"].items():
        path = (directory / name).resolve()
        if not path.is_relative_to(directory) or not path.is_file() or sha(path) != expected:
            raise ValueError("备份文件丢失或校验失败：" + name)
    return manifest


def backup(target):
    settings = get_settings()
    target = Path(target).resolve()
    objects = settings.object_root.resolve()
    if target == objects or target.is_relative_to(objects):
        raise ValueError("备份目录不能位于附件目录内部")
    target.mkdir(parents=True, exist_ok=False)
    with (target / "database.dump").open("wb") as output:
        docker(
            ["pg_dump", "-U", settings.migration_db_user, "-d", settings.db_name, "-Fc"],
            stdout=output,
        )
    if settings.object_backend == "minio":
        from app.services.objects import object_store

        store = object_store()
        for key, _ in store.entries():
            destination = target / "objects" / key
            destination.parent.mkdir(parents=True, exist_ok=True)
            with store.materialize(key) as source:
                shutil.copyfile(source, destination)
        (target / "objects").mkdir(exist_ok=True)
    elif objects.exists():
        if any(path.is_symlink() for path in objects.rglob("*")):
            raise ValueError("附件目录含符号链接，拒绝备份")
        shutil.copytree(objects, target / "objects")
    else:
        (target / "objects").mkdir()
    ledger = objects.parent / "deletions.jsonl"
    configs = objects.parent / "model-config"
    if configs.exists():
        shutil.copytree(configs, target / "model-config")
    if ledger.exists():
        shutil.copyfile(ledger, target / "deletions.jsonl")
    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            counts = {
                table.name: connection.scalar(select(func.count()).select_from(table))
                for table in Base.metadata.sorted_tables
            }
            revision = connection.scalar(text("SELECT version_num FROM app.alembic_version"))
    finally:
        engine.dispose()
    manifest = {
        "format": "praxis-backup-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "database": settings.db_name,
        "migration": revision,
        "table_counts": counts,
        "files": {
            str(p.relative_to(target)).replace("\\", "/"): sha(p)
            for p in target.rglob("*")
            if p.is_file()
        },
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    verify(target)
    return {"backup": str(target), "files": len(manifest["files"]), "migration": revision}


def replay_entity_deletions(connection, source_url):
    """Preserve committed soft deletions made after the backup in the same database."""
    latest = create_engine(source_url)
    try:
        with latest.connect() as source:
            source_schema, target_schema = inspect(source), inspect(connection)
            common_tables = set(source_schema.get_table_names(schema="app")).intersection(
                target_schema.get_table_names(schema="app")
            )
            for name in ("tasks", "projects", "goals"):
                if name not in common_tables:
                    continue
                table = Base.metadata.tables[f"app.{name}"]
                source_columns = {
                    column["name"] for column in source_schema.get_columns(name, schema="app")
                }
                target_columns = {
                    column["name"] for column in target_schema.get_columns(name, schema="app")
                }
                if "deleted_at" not in (source_columns & target_columns):
                    continue
                fields = [
                    table.c[key]
                    for key in ("deleted_at", "deleted_by", "deletion_reason")
                    if key in source_columns and key in target_columns
                ]
                records = source.execute(
                    select(table.c.id, table.c.workspace_id, *fields).where(
                        table.c.deleted_at.is_not(None)
                    )
                ).mappings()
                for record in records:
                    values = {field.name: record[field.name] for field in fields}
                    if name == "projects":
                        values["template_key"] = None
                    connection.execute(
                        update(table)
                        .where(
                            table.c.id == record["id"],
                            table.c.workspace_id == record["workspace_id"],
                            table.c.deleted_at.is_(None),
                        )
                        .values(
                            **values, version=table.c.version + 1, updated_at=record["deleted_at"]
                        )
                    )
    finally:
        latest.dispose()


def restore(source, database, objects_target):
    settings = get_settings()
    database = safe_db(database)
    if database == settings.db_name or not database.endswith("_restore_test"):
        raise ValueError("恢复只允许全新、以_restore_test结尾的独立数据库")
    source, target = Path(source).resolve(), Path(objects_target).resolve()
    if (
        target.exists()
        or target.is_relative_to(settings.object_root.resolve())
        or target.is_relative_to(source)
    ):
        raise ValueError("恢复附件目录必须是全新独立目录，不能覆盖当前目录")
    manifest = verify(source)
    # CREATE DATABASE在库已存在时失败；不执行DROP，不覆盖。
    docker(
        [
            "psql",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            settings.migration_db_user,
            "-d",
            "postgres",
            "-c",
            f'CREATE DATABASE "{database}" OWNER "{safe_db(settings.migration_db_user)}"',
        ]
    )
    with (source / "database.dump").open("rb") as dump:
        docker(
            [
                "pg_restore",
                "--exit-on-error",
                "--no-owner",
                "-U",
                settings.migration_db_user,
                "-d",
                database,
            ],
            stdin=dump,
        )
    shutil.copytree(source / "objects", target)
    admin_url = database_url.set(
        database=database,
        username=settings.migration_db_user,
        password=settings.migration_db_password.get_secret_value()
        if settings.migration_db_password
        else None,
    )
    engine = create_engine(admin_url)
    try:
        with engine.begin() as connection:
            tables = inspect(connection).get_table_names(schema="app")
            if set(tables) - {"alembic_version"} != set(manifest["table_counts"]):
                raise ValueError("备份表清单与恢复数据库不一致")
            for name, expected in manifest["table_counts"].items():
                actual = connection.scalar(text(f'SELECT count(*) FROM app."{safe_db(name)}"'))
                if actual != expected:
                    raise ValueError("恢复行数不一致：" + name)
            if (
                connection.scalar(text("SELECT version_num FROM app.alembic_version"))
                != manifest["migration"]
            ):
                raise ValueError("恢复迁移版本不一致")
            # 重放备份内与当前独立删除名单。正文不可因恢复旧备份重新可见。
            ledger_paths = {
                source / "deletions.jsonl",
                settings.object_root.resolve().parent / "deletions.jsonl",
            }
            for ledger in ledger_paths:
                if not ledger.exists():
                    continue
                for line in ledger.read_text(encoding="utf-8").splitlines():
                    item = json.loads(line)
                    from uuid import UUID

                    doc_id, space_id = UUID(item["document_id"]), UUID(item["workspace_id"])
                    key = connection.scalar(
                        text(
                            "SELECT object_key FROM app.documents "
                            "WHERE id=:id AND workspace_id=:space"
                        ),
                        {"id": doc_id, "space": space_id},
                    )
                    keys = {key} if key else set()
                    if connection.scalar(text("SELECT to_regclass('app.document_file_versions')")):
                        keys.update(
                            connection.scalars(
                                text(
                                    "SELECT object_key FROM app.document_file_versions "
                                    "WHERE document_id=:id AND workspace_id=:space "
                                    "AND object_key IS NOT NULL"
                                ),
                                {"id": doc_id, "space": space_id},
                            )
                        )
                        connection.execute(
                            text(
                                "UPDATE app.document_file_versions SET object_key=NULL "
                                "WHERE document_id=:id AND workspace_id=:space"
                            ),
                            {"id": doc_id, "space": space_id},
                        )
                    for key in keys:
                        if not re.fullmatch(r"[0-9a-f]{32}/[0-9a-f]{32}", key):
                            raise ValueError("恢复附件键无效")
                        path = (target / key).resolve()
                        if not path.is_relative_to(target):
                            raise ValueError("恢复附件路径无效")
                        path.unlink(missing_ok=True)
                    connection.execute(
                        text(
                            "DELETE FROM app.chunks WHERE document_id=:id AND workspace_id=:space"
                        ),
                        {"id": doc_id, "space": space_id},
                    )
                    if connection.scalar(text("SELECT to_regclass('app.embedding_runs')")):
                        connection.execute(
                            text(
                                "UPDATE app.embedding_runs SET vectors='[]'::jsonb, "
                                "status='deleted' WHERE document_id=:id AND workspace_id=:space"
                            ),
                            {"id": doc_id, "space": space_id},
                        )
                    connection.execute(
                        text(
                            "UPDATE app.documents SET deleted_at=COALESCE(deleted_at, now()), "
                            "status='deleted', object_key=NULL, active_version=NULL "
                            "WHERE id=:id AND workspace_id=:space"
                        ),
                        {"id": doc_id, "space": space_id},
                    )
            if manifest["database"] == settings.db_name:
                replay_entity_deletions(connection, admin_url.set(database=settings.db_name))
            connection.execute(
                text(
                    "UPDATE app.jobs SET status='queued', lease_token=NULL, lease_until=NULL "
                    "WHERE status='processing'"
                )
            )
    finally:
        engine.dispose()
    return {
        "database": database,
        "objects": str(target),
        "verified": True,
        "note": "仅在新库恢复，尚未切换应用配置；请用隔离配置执行核心流程验收",
    }


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("target")
    create.add_argument("--maintenance-confirmed", action="store_true", required=True)
    check = sub.add_parser("verify")
    check.add_argument("source")
    recover = sub.add_parser("restore")
    recover.add_argument("source")
    recover.add_argument("--database", required=True)
    recover.add_argument("--objects", required=True)
    args = parser.parse_args()
    if args.command == "create":
        result = backup(args.target)
    elif args.command == "verify":
        result = {"verified": bool(verify(args.source))}
    else:
        result = restore(args.source, args.database, args.objects)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
