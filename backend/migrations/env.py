from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL, create_engine, pool, text

from app.config import get_settings
from app.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()

if settings.migration_db_password is None:
    raise RuntimeError("执行迁移需要配置 MIGRATION_DB_PASSWORD")

migration_url = URL.create(
    drivername="postgresql+psycopg",
    username=settings.migration_db_user,
    password=settings.migration_db_password.get_secret_value(),
    host=settings.db_host,
    port=settings.db_port,
    database=settings.db_name,
)

target_metadata = Base.metadata
# 业务表统一放在模型声明的 schema 里，例如 app。
business_schema = target_metadata.schema or "public"


def include_name(name, type_, parent_names):
    if type_ == "schema":
        return name == business_schema

    return True


def ensure_business_schema(connection) -> None:
    """alembic_version 建在业务 schema 里，schema 不存在时连 upgrade 都跑不起来。"""
    connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{business_schema}"'))


def run_migrations_offline() -> None:
    context.configure(
        url=migration_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=include_name,
        version_table_schema=business_schema,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        migration_url,
        poolclass=pool.NullPool,
    )

    try:
        # 单独事务里建好 schema，避免影响 alembic 自己的迁移事务边界。
        with connectable.begin() as schema_connection:
            ensure_business_schema(schema_connection)

        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                include_schemas=True,
                include_name=include_name,
                version_table_schema=business_schema,
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()