"""Provision an isolated PostgreSQL test database using migration credentials."""

import argparse
import os
import re
from getpass import getpass

import psycopg
from psycopg import sql

from app.config import get_settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", nargs="?", default="praxis_test")
    parser.add_argument("--role", default="praxis_test_app")
    args = parser.parse_args()
    settings = get_settings()
    database, role, owner = args.database, args.role, settings.migration_db_user
    if (
        not re.fullmatch(r"[a-z][a-z0-9_]{0,57}_test", database)
        or database == settings.db_name
        or not re.fullmatch(r"[a-z][a-z0-9_]{0,53}_test_app", role)
        or role in (settings.db_user, owner)
    ):
        parser.error(
            "测试库须以 _test 结尾，专用角色须以 _test_app 结尾，且与现有应用和迁移角色不同"
        )
    if settings.migration_db_password is None:
        parser.error("请配置 MIGRATION_DB_PASSWORD")
    credentials = dict(
        host=settings.db_host,
        port=settings.db_port,
        user=owner,
        password=settings.migration_db_password.get_secret_value(),
        connect_timeout=3,
    )
    database_id, role_id, owner_id = map(sql.Identifier, (database, role, owner))
    with psycopg.connect(dbname="postgres", autocommit=True, **credentials) as connection:
        current = connection.execute(
            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s",
            (database,),
        ).fetchone()
        if current and current[0] != owner:
            parser.error("已有测试库的所有者与迁移角色不一致")
        existing = connection.execute(
            """SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole
                      OR rolreplication OR rolbypassrls)
                      AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member = pg_roles.oid)
               FROM pg_roles WHERE rolname = %s""",
            (role,),
        ).fetchone()
        if existing and not existing[0]:
            parser.error("已有测试角色包含额外权限或无法登录")
        if not existing:
            password = os.getenv("TEST_DB_PASSWORD") or getpass("测试应用角色密码: ")
            if not password:
                parser.error("测试应用角色需要密码")
            connection.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "NOREPLICATION NOBYPASSRLS PASSWORD {}"
                ).format(role_id, sql.Literal(password))
            )
        if not current:
            connection.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(database_id, owner_id))
        connection.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(database_id))
        connection.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(database_id, role_id)
        )

    with psycopg.connect(dbname=database, **credentials) as connection:
        connection.execute(
            sql.SQL("CREATE SCHEMA IF NOT EXISTS app AUTHORIZATION {}").format(owner_id)
        )
        connection.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        connection.execute("REVOKE ALL ON SCHEMA app FROM PUBLIC")
        connection.execute(sql.SQL("GRANT USAGE ON SCHEMA app TO {}").format(role_id))
        for objects, privileges in (
            ("TABLES", "SELECT, INSERT, UPDATE, DELETE"),
            ("SEQUENCES", "USAGE, SELECT"),
        ):
            connection.execute(
                sql.SQL("GRANT {} ON ALL {} IN SCHEMA app TO {}").format(
                    sql.SQL(privileges),
                    sql.SQL(objects),
                    role_id,
                )
            )
            connection.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA app GRANT {} ON {} TO {}"
                ).format(owner_id, sql.SQL(privileges), sql.SQL(objects), role_id)
            )
    print(f"{database}: app schema and grants ready for {role}")


if __name__ == "__main__":
    main()
