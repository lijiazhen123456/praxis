import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.db import engine
from app.http_errors import install_http_errors
from app.routers.ai import router as ai_router
from app.routers.dashboard import news_router
from app.routers.dashboard import router as dashboard_router
from app.routers.evidence import router as evidence_router
from app.routers.goals import router as goals_router
from app.routers.identity import router as identity_router
from app.routers.knowledge import router as knowledge_router
from app.routers.learning import router as learning_router
from app.routers.module_builder import router as module_builder_router
from app.routers.planning import router as planning_router
from app.routers.profile import router as profile_router
from app.routers.projects import router as projects_router
from app.routers.recruitment import router as recruitment_router
from app.routers.reviews import router as reviews_router
from app.routers.tasks import router as tasks_router
from app.routers.travel import router as travel_router
from app.telemetry import instrument

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

install_http_errors(app)
instrument(app)
app.include_router(identity_router)
app.include_router(goals_router)
app.include_router(tasks_router)
app.include_router(profile_router)
app.include_router(projects_router)
app.include_router(planning_router)
app.include_router(evidence_router)
app.include_router(knowledge_router)
app.include_router(reviews_router)
app.include_router(dashboard_router)
app.include_router(news_router)
app.include_router(ai_router)
app.include_router(learning_router)
app.include_router(module_builder_router)
app.include_router(recruitment_router)
app.include_router(travel_router)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    environment: str


class ReadyResponse(BaseModel):
    status: Literal["ok"]
    database: Literal["ok"]


@app.get("/health/live", response_model=HealthResponse, tags=["health"])
def get_liveness() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
    )


@app.get("/health/ready", response_model=ReadyResponse, tags=["health"])
def get_readiness() -> ReadyResponse:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.warning("数据库就绪检查失败")
        raise HTTPException(
            status_code=503,
            detail="数据库暂不可用",
        ) from None

    return ReadyResponse(
        status="ok",
        database="ok",
    )
