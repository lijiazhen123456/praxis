"""Content-free LLM metrics and durable W3C context propagation."""

from contextlib import contextmanager
from time import perf_counter

from opentelemetry import propagate, trace
from opentelemetry.trace import Status, StatusCode
from prometheus_client import Counter, Histogram

CALLS = Counter("praxis_llm_calls_total", "Provider calls", ["outcome"])
TOKENS = Counter("praxis_llm_tokens_total", "Known provider tokens", ["direction"])
DURATION = Histogram("praxis_llm_seconds", "Provider duration")
UNKNOWN = Counter("praxis_llm_usage_unknown_total", "Calls without known usage")


def capture_context():
    carrier = {}
    propagate.inject(carrier)
    return carrier


@contextmanager
def job_context(carrier, run_id, prompt):
    with trace.get_tracer("praxis.ai").start_as_current_span(
        "ai.run",
        context=propagate.extract(carrier),
        record_exception=False,
        set_status_on_exception=False,
        attributes={"praxis.run_id": str(run_id), "praxis.prompt_version": prompt},
    ):
        yield


@contextmanager
def observe(model):
    started = perf_counter()
    known = False
    with trace.get_tracer("praxis.ai").start_as_current_span(
        "chat " + model,
        record_exception=False,
        set_status_on_exception=False,
        attributes={"gen_ai.operation.name": "chat", "gen_ai.request.model": model},
    ) as span:

        def record(reply):
            nonlocal known
            known = reply.usage is not None
            if known:
                for direction, key in (("input", "prompt_tokens"), ("output", "completion_tokens")):
                    value = reply.usage[key]
                    span.set_attribute("gen_ai.usage." + direction + "_tokens", value)
                    TOKENS.labels(direction).inc(value)
            if reply.finish_reason:
                span.set_attribute("gen_ai.response.finish_reasons", [reply.finish_reason])

        try:
            yield record
        except Exception as exc:
            CALLS.labels("error").inc()
            span.set_attribute("error.type", type(exc).__name__)
            span.set_status(Status(StatusCode.ERROR))
            raise
        else:
            CALLS.labels("success").inc()
        finally:
            elapsed = perf_counter() - started
            DURATION.observe(elapsed)
            span.set_attribute("praxis.duration_ms", round(elapsed * 1000))
            span.set_attribute("praxis.usage_unknown", not known)
            if not known:
                UNKNOWN.inc()
