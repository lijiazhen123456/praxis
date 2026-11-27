"""仅用于独立_e2e_test库的浏览器全链路测试；退出时清理本进程创建的空间。"""

import threading
from contextlib import asynccontextmanager
from uuid import uuid4

import uvicorn
from pydantic import SecretStr
from sqlalchemy import create_engine, delete

from app.config import get_settings
from app.db import BackgroundSession, SessionLocal, database_url, engine
from app.main import app
from app.models import Base
from app.services.bootstrap import bootstrap_personal
from app.services.knowledge import worker_once


def main():
    settings = get_settings()
    if not settings.db_name.endswith("_e2e_test"):
        raise ValueError("浏览器测试必须使用独立_e2e_test数据库")
    if settings.migration_db_password is None:
        raise ValueError("浏览器测试需要迁移角色清理隔离空间")
    cleanup_engine = create_engine(
        database_url.set(
            username=settings.migration_db_user,
            password=settings.migration_db_password.get_secret_value(),
        )
    )
    run_id = uuid4().hex
    with SessionLocal.begin() as session:
        owner = bootstrap_personal(
            session,
            email=f"e2e-{run_id}@test.example",
            display_name="端到端学习者",
            workspace_name="浏览器测试空间",
        )
    settings.local_user_id = owner.user_id
    settings.local_access_token = SecretStr("v0-e2e-only-token")
    settings.app_env = "local"
    settings.object_backend = "local"
    settings.object_root = settings.object_root / run_id
    settings.redis_url = None
    stop = threading.Event()

    def work():
        while not stop.is_set():
            worker_once(BackgroundSession)
            stop.wait(0.2)

    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application):
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        try:
            async with original(application):
                yield
        finally:
            stop.set()
            thread.join(timeout=10)
            # 仅删除刚创建的测试用户空间，绝不删除其他记录或数据库。
            with cleanup_engine.begin() as session:
                for table in reversed(Base.metadata.sorted_tables):
                    if "workspace_id" in table.c:
                        session.execute(
                            delete(table).where(table.c.workspace_id == owner.workspace_id)
                        )
                    elif table.name == "workspaces":
                        session.execute(delete(table).where(table.c.id == owner.workspace_id))
                    elif table.name == "user_profiles":
                        session.execute(delete(table).where(table.c.user_id == owner.user_id))
                    elif table.name == "users":
                        session.execute(delete(table).where(table.c.id == owner.user_id))
            engine.dispose()
            cleanup_engine.dispose()

    app.router.lifespan_context = lifespan
    uvicorn.run(app, host="127.0.0.1", port=8012, access_log=False)


if __name__ == "__main__":
    main()
