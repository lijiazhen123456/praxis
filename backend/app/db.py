from sqlalchemy import URL, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

settings = get_settings()

database_url = URL.create(
    drivername="postgresql+psycopg",
    username=settings.db_user,
    password=settings.db_password.get_secret_value(),
    host=settings.db_host,
    port=settings.db_port,
    database=settings.db_name,
)

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    connect_args={
        "connect_timeout": 3,
        "options": "-c statement_timeout=3000",
    },
)

SessionLocal = sessionmaker(
    bind=engine,
    expire_on_commit=False,
)


@event.listens_for(Session, "after_begin")
def set_transaction_scope(session, transaction, connection):
    if connection.dialect.name == "postgresql" and not transaction.nested:
        connection.execute(
            text(
                "SELECT set_config('praxis.workspace_id', :scope, true), "
                "set_config('praxis.background', :background, true)"
            ),
            {
                "scope": session.info.get("workspace_scope", ""),
                "background": "on" if session.info.get("background") else "",
            },
        )


def bind_workspace(session, workspace_id):
    scope = str(workspace_id)
    session.info["workspace_scope"] = scope
    session.execute(
        text("SELECT set_config('praxis.workspace_id', :scope, true)"), {"scope": scope}
    )


BackgroundSession = sessionmaker(bind=engine, expire_on_commit=False, info={"background": True})
