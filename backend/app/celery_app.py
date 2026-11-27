"""Schedule durable database jobs without placing user content in the broker."""

import os

from celery import Celery
from celery.signals import worker_ready
from opentelemetry import trace
from prometheus_client import CollectorRegistry, multiprocess, start_http_server

from app.config import get_settings
from app.db import BackgroundSession
from app.services.ai_runs import worker_once as chat
from app.services.embeddings import worker_once as embeddings
from app.services.knowledge import worker_once as documents
from app.services.recruitment import worker_once as recruitment_worker
from app.services.search_runs import worker_once as search
from app.telemetry import JOBS, job_stage, setup_tracing

settings = get_settings()
setup_tracing()
app = Celery(
    "praxis", broker=(settings.redis_url.get_secret_value() if settings.redis_url else None)
)
WORKERS = {
    "documents": documents,
    "chat": chat,
    "embeddings": embeddings,
    "search": search,
    "recruitment": recruitment_worker,
}
app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        queue: {
            "task": "praxis.drain",
            "schedule": 5.0,
            "args": [queue],
            "options": {"queue": queue, "expires": 10},
        }
        for queue in WORKERS
    },
)


@app.task(name="praxis.drain", acks_late=False)
def drain(queue):
    # Database leases protect concurrent claims. Failed paid calls are not resubmitted.
    for _ in range(10):
        with (
            JOBS.labels(queue).time(),
            job_stage(queue, "poll"),
            trace.get_tracer(__name__).start_as_current_span("queue." + queue),
        ):
            if not WORKERS[queue](BackgroundSession):
                break


@worker_ready.connect
def expose_worker_metrics(**_):
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return
    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    start_http_server(9108, registry=registry)
