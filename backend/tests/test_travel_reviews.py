import asyncio
import json
from uuid import UUID, uuid4

import httpx
import pytest
from test_learning_plans import CURRICULUM, Factory, create

from app.models.ai import AIRun
from app.models.recruitment import RecruitmentProfile
from app.models.travel import TravelState
from app.services import ai_runs, travel_learning
from app.services.ai_breakdown import AISettings, ProviderReply

HEADERS = {"Authorization": "Bearer test-token"}
STATE = {
    "kind": "travel",
    "title": "新加坡旅行英语",
    "target": "2027-02-01",
    "hours": 3,
    "brief": "练习入住和点餐",
    "done": ["0-0"],
    "ratings": {},
    "drafts": {"scene-hotel": "I have a reservation."},
    "answers": {},
    "reviewed": ["reservation"],
}


def base(api):
    return f"/v1/workspaces/{api[2].workspace_id}/travel"


def test_english_quiz_persistence_and_unified_review_queue(api):
    client, _, owner, other = api
    endpoint = base(api)
    queue = f"/v1/workspaces/{owner.workspace_id}/learning-plans/review-queue"
    answers = [
        {"id": f"practice-{index}", "tag": "餐厅点单", "selected": 0, "correct": index > 0}
        for index in range(10)
    ]
    attempt = {"id": str(uuid4()), "at": "2026-11-27T07:00:00Z", "answers": answers}
    saved = client.post(endpoint + "/quiz-results", headers=HEADERS, json=attempt)
    assert saved.status_code == 200 and saved.json()["correct"] == 9
    assert (
        client.post(endpoint + "/quiz-results", headers=HEADERS, json=attempt).json()
        == saved.json()
    )
    assert client.get(queue, headers=HEADERS).json()[0]["topic"] == "餐厅点单"
    assert client.get(endpoint + "/state", headers=HEADERS).json() == {"version": 0, "state": None}
    assert (
        client.put(
            endpoint + "/state",
            headers=HEADERS,
            json={
                "expected_version": 0,
                "state": STATE,
            },
        ).status_code
        == 200
    )
    assert len(client.get(endpoint + "/quiz-results", headers=HEADERS).json()) == 1
    foreign = f"/v1/workspaces/{other.workspace_id}/travel/quiz-results"
    assert client.get(foreign, headers=HEADERS).status_code == 404
    answers[0]["correct"] = True
    next_attempt = {"id": str(uuid4()), "at": "2026-11-27T07:30:00Z", "answers": answers}
    assert (
        client.post(endpoint + "/quiz-results", headers=HEADERS, json=next_attempt).status_code
        == 200
    )
    assert client.get(queue, headers=HEADERS).json() == []


def test_travel_cloud_version_and_personal_scope(api):
    client, session, owner, other = api
    url = base(api) + "/state"
    assert client.get(url, headers=HEADERS).json() == {"version": 0, "state": None}
    saved = client.put(url, headers=HEADERS, json={"expected_version": 0, "state": STATE})
    assert saved.status_code == 200, saved.text
    assert (
        client.get(url, headers=HEADERS).json()["state"]["drafts"]["scene-hotel"]
        == "I have a reservation."
    )
    assert (
        client.put(url, headers=HEADERS, json={"expected_version": 0, "state": STATE}).status_code
        == 409
    )
    card = {
        "word": "power adapter",
        "meaning": "电源适配器",
        "scene": "酒店",
        "sentence": "Could I borrow a power adapter?",
        "sound": "",
    }
    updated = client.put(
        url,
        headers=HEADERS,
        json={
            "expected_version": saved.json()["version"],
            "state": {**STATE, "personalVocabulary": [card]},
        },
    )
    assert updated.status_code == 200, updated.text
    assert client.get(url, headers=HEADERS).json()["state"]["personalVocabulary"] == [card]
    session.add(
        TravelState(
            workspace_id=owner.workspace_id,
            actor_id=other.user_id,
            state={**STATE, "brief": "other-private"},
        )
    )
    session.add(
        RecruitmentProfile(
            workspace_id=owner.workspace_id,
            actor_id=other.user_id,
            experience="other-resume-private",
        )
    )
    session.flush()
    response = client.get(f"/v1/workspaces/{owner.workspace_id}/export", headers=HEADERS)
    assert response.status_code == 200
    assert "other-private" not in response.text and "other-resume-private" not in response.text
    assert len(response.json()["tables"]["travel_states"]) == 1


def test_vocabulary_cursor_coexists_with_snapshot(api):
    client, _, _, _ = api
    root = base(api)
    cursor = {"word": "boarding pass", "category": "原书第 52 页", "query": "", "imported": True}
    assert client.put(root + "/dk-progress", headers=HEADERS, json=cursor).json() == cursor
    assert client.get(root + "/state", headers=HEADERS).json() == {"version": 0, "state": None}
    saved = client.put(
        root + "/state", headers=HEADERS, json={"expected_version": 0, "state": STATE}
    )
    assert saved.status_code == 200, saved.text
    assert client.get(root + "/dk-progress", headers=HEADERS).json() == cursor
    assert "_dk_cursor" not in saved.json()["state"]


def test_english_study_reuses_pending_and_ready_run(api, monkeypatch):
    client, session, _, _ = api
    settings = AISettings(
        _env_file=None, ai_base_url="https://model.example/v1", ai_model="test", ai_api_key="secret"
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: settings)
    endpoint = base(api) + "/study-ai"
    params = {"kind": "source_words", "prompt": "Extract English words about airport boarding."}
    assert client.post(endpoint + "/history", headers=HEADERS, json=params).json() is None
    first = client.post(endpoint, headers=HEADERS, json={**params, "request_id": str(uuid4())})
    assert first.status_code == 202, first.text
    run_id = first.json()["id"]
    for status in ("queued", "ready"):
        if status == "ready":
            run = session.get(AIRun, UUID(run_id))
            run.status = "ready"
            run.result = {"content": '{"words":[{"word":"boarding"}]}'}
            session.commit()
        repeated = client.post(
            endpoint, headers=HEADERS, json={**params, "request_id": str(uuid4())}
        )
        assert repeated.status_code == 202 and repeated.json()["id"] == run_id
        assert repeated.json()["status"] == status
        saved = client.post(endpoint + "/history", headers=HEADERS, json=params)
        assert saved.status_code == 200 and saved.json()["id"] == run_id

    refresh = {**params, "refresh": True, "request_id": str(uuid4())}
    updated = client.post(endpoint, headers=HEADERS, json=refresh)
    assert updated.status_code == 202 and updated.json()["id"] != run_id
    assert client.post(endpoint, headers=HEADERS, json=refresh).json()["id"] == updated.json()["id"]


def test_expression_uses_ai_budget_and_consent(api, monkeypatch):
    client, session, owner, _ = api
    settings = AISettings(
        _env_file=None, ai_base_url="https://model.example/v1", ai_model="test", ai_api_key="secret"
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: settings)
    request = {
        "request_id": str(uuid4()),
        "scene": "hotel",
        "context": "询问入住",
        "answer": "I want check in.",
        "allow_external": False,
    }
    assert client.post(base(api) + "/expressions", headers=HEADERS, json=request).status_code == 422
    request["allow_external"] = True
    run = client.post(base(api) + "/expressions", headers=HEADERS, json=request).json()
    assert (
        client.post(base(api) + "/expressions", headers=HEADERS, json=request).json()["id"]
        == run["id"]
    )
    result = {
        "corrected_text": "Could I check in, please?",
        "explanation": "使用礼貌请求，并补齐表达。",
        "alternatives": ["I'd like to check in."],
        "practice_tip": "先读清 check in，再连成一句。",
    }
    monkeypatch.setattr(
        ai_runs.provider,
        "call_provider",
        lambda *a, **k: ProviderReply(
            json.dumps(result),
            {"prompt_tokens": 5, "completion_tokens": 10, "total_tokens": 15},
            "x",
        ),
    )
    ai_runs.worker_once(Factory(session), UUID(run["id"]))
    records = client.get(
        base(api) + "/expressions", headers=HEADERS, params={"scene": "hotel"}
    ).json()
    assert records[0]["status"] == "ready" and records[0]["result"] == result
    assert (
        client.post(
            base(api) + "/expressions",
            headers=HEADERS,
            json={
                **request,
                "request_id": str(uuid4()),
            },
        ).json()["id"]
        == run["id"]
    )


def test_live_feed_metadata_parser_and_unsafe_xml():
    content = (
        b"<rss><channel><item><title>A real feed item</title>"
        b"<link>http://www.bbc.co.uk/learningenglish/example</link>"
        b"<pubDate>Wed, 18 Nov 2026 09:00:00 GMT</pubDate>"
        b'<enclosure url="http://open.live.bbc.co.uk/example/proto/http/audio.mp3"/>'
        b"</item></channel></rss>"
    )
    parsed = travel_learning.parse_feed(content)
    assert (
        parsed[0]["audio_url"] == "https://open.live.bbc.co.uk/example/proto/https/audio.mp3"
        and "2026-11-18" in parsed[0]["published_at"]
        and parsed[0]["url"] == "https://www.bbc.co.uk/learningenglish/example"
        and parsed[0]["category"] == "节目音频"
    )
    with pytest.raises(ValueError):
        travel_learning.parse_feed(b"<!DOCTYPE rss><rss/>")


def test_weekly_reads_archive_and_backfills_only_on_request(monkeypatch):
    records = {}
    requests = []
    original_client = httpx.AsyncClient

    async def read(key):
        return records.get(key)

    async def write(key, value, ttl):
        assert ttl is None
        records[key] = value

    def upstream(request):
        requests.append(request.url)
        return httpx.Response(200, content=b"<rss/>")

    monkeypatch.setattr(travel_learning.shared_cache, "read", read)
    monkeypatch.setattr(travel_learning.shared_cache, "write", write)
    monkeypatch.setattr(travel_learning, "_weekly_snapshot", None)
    monkeypatch.setattr(travel_learning, "_weekly_lock", asyncio.Lock())
    monkeypatch.setattr(
        travel_learning.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(transport=httpx.MockTransport(upstream), **kwargs),
    )
    monkeypatch.setattr(
        travel_learning,
        "parse_feed",
        lambda _: [
            {"url": f"https://example.org/{day}", "published_at": f"2026-11-{day:02d}T00:00:00Z"}
            for day in range(1, 19)
        ],
    )

    async def exercise():
        assert (await travel_learning.weekly())["status"] == "empty"
        assert not requests
        recent = await travel_learning.refresh_weekly()
        assert len(recent["items"]) == recent["added_count"] == 15
        older = await travel_learning.refresh_weekly(backfill=True)
        assert len(older["items"]) == 18 and older["added_count"] == 3
        assert [item["url"] for item in older["items"]][-1] == "https://example.org/1"
        assert len((await travel_learning.weekly())["items"]) == 18
        assert len(requests) == 2

    asyncio.run(exercise())


def test_review_queue_saves_answer_and_schedules_next_due(api):
    client, session, owner, other = api
    plans, plan = create(api)
    active = client.post(
        plans + f"/{plan['id']}/confirm",
        headers=HEADERS,
        json={"expected_version": plan["version"], "curriculum": CURRICULUM},
    ).json()
    queue = client.get(plans + "/review-queue", headers=HEADERS)
    assert queue.status_code == 200, queue.text
    item = queue.json()[0]
    assert item["prompt"] == CURRICULUM["stages"][0]["questions"][0]["question"]
    reviewed = client.post(
        plans + f"/{plan['id']}/review",
        headers=HEADERS,
        json={
            "expected_version": item["expected_version"],
            "stage": 0,
            "question": 0,
            "outcome": "good",
            "answer": "通过连接关联表数据。",
        },
    )
    assert reviewed.status_code == 200, reviewed.text
    assert client.get(plans + "/review-queue", headers=HEADERS).json() == []
    notes = reviewed.json()["progress"]["notes"]
    assert (
        notes["question-0-0"] == "通过连接关联表数据。"
        and json.loads(notes["review-0-0"])["interval"] >= 3
    )
    assert (
        client.post(
            plans + f"/{plan['id']}/review",
            headers=HEADERS,
            json={
                "expected_version": active["version"],
                "stage": 0,
                "question": 0,
                "outcome": "easy",
            },
        ).status_code
        == 409
    )


def test_english_source_link_extracts_bounded_text(api, monkeypatch):
    client, _, owner, _ = api
    monkeypatch.setattr(
        travel_learning,
        "fetch_public_content",
        lambda url: ("<html><body>ignored</body></html>", url, "text/html"),
    )
    monkeypatch.setattr(
        travel_learning,
        "article_markdown",
        lambda html, url: (
            "Airport listening",
            "# Airport listening\n\nAt the airport, please show your boarding pass and passport.",
        ),
    )
    response = client.post(
        base(api) + "/source",
        headers=HEADERS,
        json={"url": "https://example.com/listening"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["title"] == "Airport listening"
    assert "boarding pass" in data["text"]
    assert data["url"] == "https://example.com/listening"
