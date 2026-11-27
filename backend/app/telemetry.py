from contextlib import contextmanager
from time import perf_counter

from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.config import get_settings

REQUESTS = Counter("praxis_http_requests_total", "HTTP requests", ["route", "method", "status"])
LATENCY = Histogram("praxis_http_seconds", "HTTP latency", ["route", "method"])
JOBS = Histogram("praxis_job_seconds", "Background queue execution", ["queue"])
JOB_STAGES = Histogram(
    "praxis_job_stage_seconds",
    "Job stage duration",
    ["queue", "stage"],
    buckets=(0.01, 0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300, 900, float("inf")),
)
JOB_STAGE_RESULTS = Counter(
    "praxis_job_stage_results_total", "Job stage result", ["queue", "stage", "outcome"]
)
JOB_OUTCOMES = Counter("praxis_job_results_total", "Job results", ["queue", "status"])


@contextmanager
def job_stage(queue, stage):
    started = perf_counter()
    outcome = "error"
    try:
        yield
        outcome = "ok"
    finally:
        JOB_STAGES.labels(queue, stage).observe(perf_counter() - started)
        JOB_STAGE_RESULTS.labels(queue, stage, outcome).inc()


def instrument(app):
    @app.middleware("http")
    async def metrics(request, call_next):
        start = perf_counter()
        response = await call_next(request)
        route = getattr(request.scope.get("route"), "path", "unmatched")
        REQUESTS.labels(route, request.method, str(response.status_code)).inc()
        LATENCY.labels(route, request.method).observe(perf_counter() - start)
        return response

    @app.get("/metrics", include_in_schema=False)
    def prometheus():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    setup_tracing()
    if get_settings().otel_endpoint:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app, excluded_urls="health/.*,metrics")


_tracing_ready = False


def setup_tracing():
    global _tracing_ready
    if _tracing_ready:
        return
    endpoint = get_settings().otel_endpoint
    if endpoint:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider = TracerProvider(resource=Resource.create({"service.name": "praxis-api"}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
        trace.set_tracer_provider(provider)
        _tracing_ready = True
        # Framework instrumentation is attached separately in instrument().
        HTTPXClientInstrumentor().instrument()
