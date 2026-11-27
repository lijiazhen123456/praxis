import json

import httpx
import pytest

from app.services.ai_breakdown import AISettings, answer_only, stream_provider


def test_answer_only_hides_split_and_unfinished_reasoning():
    assert answer_only("<thi") == ""
    assert answer_only("<think>private</thi") == ""
    assert answer_only("<think>private</think> 正文<thi") == "正文"
    assert answer_only("<thinking>private</thinking>正文") == "正文"


def settings():
    return AISettings(ai_base_url="https://example.test/v1", ai_model="test", ai_api_key="secret")


def test_stream_deltas_and_usage():
    frames = [
        {"id": "request", "choices": [{"delta": {"content": "你好"}}]},
        {"choices": [{"delta": {"content": "世界"}, "finish_reason": "stop"}]},
        {"choices": [], "usage": {"prompt_tokens": 4, "completion_tokens": 2}},
    ]
    content = "".join("data: " + json.dumps(f) + "\n\n" for f in frames)
    content += "data: [DONE]\n\n"
    chunks = []
    reply = stream_provider(
        settings(),
        [],
        chunks.append,
        httpx.MockTransport(lambda _: httpx.Response(200, text=content)),
    )
    assert chunks == ["你好", "你好世界"]
    assert reply.usage["total_tokens"] == 6


def test_incomplete_stream_is_unknown_not_retried():
    calls = []

    def response(request):
        calls.append(request)
        return httpx.Response(200, text='data: {"choices": []}\n\n')

    with pytest.raises(httpx.ReadError):
        stream_provider(settings(), [], lambda _: None, httpx.MockTransport(response))
    assert len(calls) == 1


def test_langsmith_export_is_metadata_only(monkeypatch):
    import langsmith

    from app.services.langsmith_trial import workflow_trial

    recorded = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def create_run(self, **kwargs):
            recorded.append(kwargs)

        def update_run(self, *args, **kwargs):
            recorded.append(kwargs)

        def flush(self):
            pass

    monkeypatch.setattr(langsmith, "Client", Client)
    monkeypatch.setenv("PRAXIS_LANGSMITH_TRIAL", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "test")
    with workflow_trial(2) as record:
        record(
            {
                "trace": [{"node": "generate", "private": "secret"}],
                "calls": [{}],
                "answer": {"citation_numbers": [1]},
            }
        )
    assert "secret" not in str(recorded)
    assert recorded[1]["outputs"]["calls"] == 1


def test_observability_has_tokens_and_no_content(monkeypatch):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from app import llm_observability as obs
    from app.services.ai_breakdown import ProviderReply

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(obs.trace, "get_tracer", lambda _: provider.get_tracer("test"))
    with obs.observe("test") as record:
        record(ProviderReply("private answer", {"prompt_tokens": 4, "completion_tokens": 2}, None))
    attrs = dict(exporter.get_finished_spans()[0].attributes)
    assert attrs["gen_ai.usage.input_tokens"] == 4
    assert attrs["praxis.usage_unknown"] is False
    assert "private answer" not in str(attrs)


def test_durable_trace_carrier_links_worker(monkeypatch):
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider

    from app import llm_observability as obs

    provider = TracerProvider()
    tracer = provider.get_tracer("test")
    monkeypatch.setattr(obs.trace, "get_tracer", lambda _: tracer)
    with tracer.start_as_current_span("request") as parent:
        carrier = obs.capture_context()
        parent_id = parent.get_span_context().trace_id
    with obs.job_context(carrier, "run-id", "test"):
        assert trace.get_current_span().get_span_context().trace_id == parent_id
