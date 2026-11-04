#!/bin/sh
# 仅在数据卷为空（首次初始化）时由 postgres 官方镜像执行。
# 作用：创建应用角色 praxis_app 并授予最小权限；密码取自 backend/.env 的 DB_PASSWORD
# （compose 已通过 env_file 把 backend/.env 注入容器）。
set -eu

: "${DB_PASSWORD:?缺少 DB_PASSWORD：请在 backend/.env 中设置，compose 会通过 env_file 注入}"

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  -v dbname="$POSTGRES_DB" \
  -v db_owner="$POSTGRES_USER" \
  -v app_password="$DB_PASSWORD" <<'SQL'
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'praxis_app') THEN
    CREATE ROLE praxis_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
  END IF;
END
$$;

ALTER ROLE praxis_app WITH LOGIN PASSWORD :'app_password';

GRANT CONNECT ON DATABASE :"dbname" TO praxis_app;

-- 业务表放在 app schema（见 backend/app/models/base.py），归迁移账号所有；
-- 应用角色只拿 USAGE，不能建表，也不能当表 owner。
CREATE SCHEMA IF NOT EXISTS app AUTHORIZATION :"db_owner";
GRANT USAGE ON SCHEMA app TO praxis_app;

-- 迁移账号建表后，应用角色自动获得业务表的 DML 权限。
ALTER DEFAULT PRIVILEGES FOR ROLE :"db_owner" IN SCHEMA app
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO praxis_app;
ALTER DEFAULT PRIVILEGES FOR ROLE :"db_owner" IN SCHEMA app
  GRANT USAGE, SELECT ON SEQUENCES TO praxis_app;
SQL
