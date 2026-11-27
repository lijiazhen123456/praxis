import hashlib
import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from test_learning_plans import CURRICULUM, payload

from app.models.ai import AIRun
from app.models.recruitment import RecruitmentJob
from app.services import ai_runs, recruitment, recruitment_sources
from app.services.ai_breakdown import AISettings, ProviderReply

HEADERS = {"Authorization": "Bearer test-token"}
CONTENT = "使用 Python、SQL、RAG 开发金融知识助手，负责 API 设计、性能评估与上线。"
EXPERIENCE = "使用 Python 和 SQL 开发过 API，做过数据库查询优化。"
ANALYSIS = {
    "overview": "金融科技开发岗位",
    "highlights": ["检索与工程交付"],
    "skills": [
        {
            "name": "Python",
            "requirement_quote": "Python",
            "experience_quote": "Python",
            "advice": "通过项目验证",
        },
        {
            "name": "RAG",
            "requirement_quote": "RAG",
            "experience_quote": "",
            "advice": "补齐检索评估",
        },
    ],
    "risks": ["真实招聘状态请核实原站"],
    "learning_focus": ["补齐 RAG 实验与评估"],
    "fit_notes": "经历覆盖 Python，RAG 待验证",
}


class Factory:
    def __init__(self, session):
        self.session = session

    @contextmanager
    def begin(self):
        yield self.session
        self.session.flush()

    @contextmanager
    def __call__(self):
        yield self.session


@pytest.fixture
def settings(monkeypatch):
    config = AISettings(
        _env_file=None,
        ai_base_url="https://example.test/v1",
        ai_model="test",
        ai_api_key="secret",
        ai_daily_call_limit=100,
        ai_daily_token_limit=2000000,
    )
    monkeypatch.setattr(ai_runs, "settings_for_ai", lambda: config)
    return config


def board(api):
    client, session, owner, other = api
    return f"/v1/workspaces/{owner.workspace_id}/recruitment"


def add(api, title="金融 AI 工程师", url="https://www.zhipin.com/job_detail/example.html"):
    response = api[0].post(
        board(api) + "/jobs",
        headers=HEADERS,
        json={
            "title": title,
            "company": "测试金融科技公司",
            "url": url,
            "content": CONTENT,
            "sector": "fintech",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_matching_is_experience_coverage_not_desired_skills():
    class Job:
        title = "Java工程师"
        content = "Java 与 JavaScript、Python、SQL"

    result = recruitment.matching(Job(), "我使用 Java 和 SQL")
    assert result["matched"] == ["Java", "SQL"] and "JavaScript" in result["missing"]
    assert recruitment.matching(Job(), "")["score"] is None


def test_import_bookmark_profile_sort_and_scope(api):
    client, session, owner, other = api
    base = board(api)
    first = add(api)
    again = add(api)
    assert first["id"] == again["id"]
    assert (
        client.put(base + "/profile", headers=HEADERS, json={"experience": EXPERIENCE}).status_code
        == 200
    )
    jobs = client.get(base + "/jobs", headers=HEADERS).json()
    assert jobs["has_experience"] and jobs["items"][0]["match"]["matched"]
    current = jobs["items"][0]
    next_page = client.get(base + "/jobs", headers=HEADERS, params={"offset": 1, "limit": 1})
    assert next_page.json()["total"] == 1 and next_page.json()["items"] == []
    unknown = client.get(base + "/jobs", headers=HEADERS, params={"date_range": "unknown"})
    assert [item["id"] for item in unknown.json()["items"]] == [current["id"]]
    week = client.get(base + "/jobs", headers=HEADERS, params={"date_range": "week"})
    assert week.json()["total"] == 0
    for field, keyword, expected in [
        ("company", "金融科技", 1),
        ("title", "金融 AI", 1),
        ("all", "金融科技 Python", 1),
        ("company", "Python", 0),
        ("title", "金融科技", 0),
        ("all", "%", 0),
        ("all", "不存在", 0),
    ]:
        result = client.get(
            base + "/jobs", headers=HEADERS, params={"search_field": field, "keyword": keyword}
        )
        assert result.status_code == 200
        assert result.json()["total"] == expected, (field, keyword, result.text)
    saved = client.put(
        base + f"/jobs/{current['id']}/bookmark",
        headers=HEADERS,
        json={"bookmarked": False, "expected_version": current["version"]},
    )
    assert saved.status_code == 200
    assert not client.get(base + "/jobs", headers=HEADERS, params={"bookmarked": True}).json()[
        "items"
    ]
    assert (
        client.put(
            base + f"/jobs/{current['id']}/bookmark",
            headers=HEADERS,
            json={"bookmarked": True, "expected_version": current["version"]},
        ).status_code
        == 409
    )
    assert (
        client.get(
            f"/v1/workspaces/{other.workspace_id}/recruitment/jobs", headers=HEADERS
        ).status_code
        == 404
    )
    context = type("C", (), {"workspace_id": owner.workspace_id, "user_id": other.user_id})()
    with pytest.raises(Exception) as exc:
        recruitment.owned_job(session, context, UUID(first["id"]))
    assert exc.value.status_code == 404
    bad = client.post(
        base + "/jobs",
        headers=HEADERS,
        json={"title": "x", "company": "y", "url": "javascript:alert(1)", "content": CONTENT},
    )
    assert bad.status_code == 422


def test_refresh_keeps_saved_jobs_when_one_source_fails(api, monkeypatch):
    client, session, owner, _ = api
    base = board(api)
    job = add(api)
    stored = session.get(RecruitmentJob, UUID(job["id"]))
    stored.source = "citics"
    stored.external_id = "5449"
    session.flush()

    def fetch(key):
        if key == "citics":
            return [
                {
                    "external_id": "5449",
                    "title": "更新后的 AI 工程师",
                    "company": "中信证券",
                    "sector": "securities",
                    "location": "上海",
                    "url": "https://careers.citics.com/social/headquarters",
                    "content": CONTENT,
                    "content_hash": hashlib.sha256(CONTENT.encode()).hexdigest(),
                    "published_at": None,
                    "date_kind": "unknown",
                    "expires_at": None,
                }
            ], {"status": "ready", "count": 1}
        return [], {"status": "unavailable", "message": "source down"}

    monkeypatch.setattr(recruitment_sources, "fetch_source", fetch)
    request = {"request_id": str(uuid4())}
    run = client.post(base + "/refresh", headers=HEADERS, json=request).json()
    assert client.post(base + "/refresh", headers=HEADERS, json=request).json()["id"] == run["id"]
    assert recruitment.worker_once(Factory(session), UUID(run["id"]))
    result = client.get(base + "/jobs", headers=HEADERS).json()["items"]
    assert (
        len(result) == 1 and result[0]["bookmarked"] and result[0]["title"] == "更新后的 AI 工程师"
    )
    refresh = client.get(base + "/refreshes", headers=HEADERS).json()[0]
    assert refresh["status"] == "ready" and refresh["results"]["stripe"]["status"] == "unavailable"
    assert (
        client.post(
            base + "/refresh", headers=HEADERS, json={"request_id": str(uuid4())}
        ).status_code
        == 429
    )


def test_official_parsers_and_limits():
    body = {
        "jobs": [
            {
                "id": 1,
                "title": "Python Engineer",
                "absolute_url": "https://stripe.com/jobs/1",
                "location": {"name": "Remote"},
                "content": "&lt;p&gt;Use Python&lt;/p&gt;",
                "updated_at": "2026-11-10T12:00:00Z",
            }
        ]
    }
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=body))
    jobs, status = recruitment_sources.fetch_source("stripe", transport)
    assert (
        status["status"] == "ready"
        and jobs[0]["content"] == "Use Python"
        and jobs[0]["date_kind"] == "updated"
    )
    failed = recruitment_sources.fetch_source(
        "stripe", httpx.MockTransport(lambda request: httpx.Response(429))
    )
    assert failed[1]["status"] == "limited"

    def no_network(request):
        raise AssertionError("manual source must not be fetched")

    assert (
        recruitment_sources.fetch_source("boss", httpx.MockTransport(no_network))[1]["status"]
        == "manual"
    )


def test_analysis_and_route_update_are_reviewed_and_idempotent(api, settings, monkeypatch):
    client, session, owner, _ = api
    base = board(api)
    job = add(api)
    client.put(base + "/profile", headers=HEADERS, json={"experience": EXPERIENCE})
    plans = f"/v1/workspaces/{owner.workspace_id}/learning-plans"
    plan = client.post(plans, headers=HEADERS, json=payload()).json()
    active = client.post(
        plans + f"/{plan['id']}/confirm",
        headers=HEADERS,
        json={"expected_version": plan["version"], "curriculum": CURRICULUM},
    ).json()
    request = {"request_id": str(uuid4()), "allow_external": True, "plan_id": plan["id"]}
    run = client.post(base + f"/jobs/{job['id']}/analyze", headers=HEADERS, json=request).json()
    monkeypatch.setattr(
        ai_runs.provider,
        "call_provider",
        lambda *a, **k: ProviderReply(
            json.dumps(ANALYSIS),
            {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            "x",
        ),
    )
    assert ai_runs.worker_once(Factory(session), UUID(run["id"]))
    analysis = client.get(base + f"/jobs/{job['id']}/analyses", headers=HEADERS).json()[0]
    assert analysis["status"] == "ready"
    apply = {
        "run_id": run["id"],
        "plan_id": plan["id"],
        "expected_plan_version": active["version"],
        "request_id": str(uuid4()),
        "allow_external": True,
    }
    updated = client.post(base + f"/jobs/{job['id']}/apply-to-plan", headers=HEADERS, json=apply)
    assert updated.status_code == 202, updated.text
    data = updated.json()
    assert data["plan"]["status"] == "draft"
    assert data["plan"]["curriculum"] == active["curriculum"]
    assert "RAG" in data["plan"]["profile"]["requirements"]
    duplicate = client.post(base + f"/jobs/{job['id']}/apply-to-plan", headers=HEADERS, json=apply)
    assert duplicate.json()["run"]["id"] == data["run"]["id"]
    assert session.get(AIRun, UUID(data["run"]["id"])).input["recruitment_analysis_id"] == run["id"]


def test_analysis_quotes_and_changed_job_are_rejected(api, settings, monkeypatch):
    with pytest.raises(ValueError):
        recruitment.decode(
            json.dumps(
                {
                    **ANALYSIS,
                    "skills": [
                        {
                            "name": "Python",
                            "requirement_quote": "不存在的要求",
                            "experience_quote": "",
                            "advice": "补齐",
                        }
                    ],
                }
            ),
            {"job": {"content": CONTENT}, "experience": EXPERIENCE},
        )
    client, session, owner, _ = api
    base = board(api)
    job = add(api)
    assert (
        client.post(
            base + f"/jobs/{job['id']}/analyze", headers=HEADERS, json={"request_id": str(uuid4())}
        ).status_code
        == 422
    )


def test_unknown_publication_dates_do_not_become_fetch_dates(api):
    client, session, _, _ = api
    base = board(api)
    add(api, url="https://example.com/1")
    second = add(api, title="较新岗位", url="https://example.com/2")
    item = session.get(RecruitmentJob, UUID(second["id"]))
    item.published_at = datetime.now(UTC) - timedelta(days=1)
    session.flush()
    jobs = client.get(base + "/jobs", headers=HEADERS, params={"sort": "recent"}).json()["items"]
    assert jobs[0]["id"] == second["id"] and jobs[-1]["published_at"] is None


def test_bank_jobs_filter_by_city_and_development_or_ai(api):
    client = api[0]
    base = board(api)
    for index, (title, city, sector) in enumerate(
        [
            ("Java 后端开发", "北京市", "bank"),
            ("大模型算法工程师", "Shanghai", "bank"),
            ("Python 软件开发", "深圳", "bank"),
            ("客户经理", "上海市", "bank"),
            ("AI 工程师", "上海市", "fintech"),
        ]
    ):
        result = client.post(
            base + "/jobs",
            headers=HEADERS,
            json={
                "title": title,
                "company": "测试银行",
                "location": city,
                "url": f"https://example.com/jobs/{index}",
                "content": CONTENT,
                "sector": sector,
            },
        )
        assert result.status_code == 201, result.text
    params = {
        "city": "北京,上海",
        "sector": "bank",
        "direction": "development_ai",
        "market": "domestic",
        "search_field": "company",
        "keyword": "测试银行",
    }
    response = client.get(base + "/jobs", headers=HEADERS, params=params)
    assert {job["title"] for job in response.json()["items"]} == {
        "Java 后端开发",
        "大模型算法工程师",
    }
    response = client.get(base + "/jobs", headers=HEADERS, params={**params, "direction": "ai"})
    assert [job["title"] for job in response.json()["items"]] == ["大模型算法工程师"]


def test_spdb_crawls_public_social_recruitment_pages():
    from urllib.parse import parse_qs

    import httpx

    from app.services.recruitment_sources import fetch_source

    def handler(request):
        assert request.url.host == "job.spdb.com.cn"
        if request.url.path == "/socialJob":
            return httpx.Response(
                200,
                text='<form id="socialJobForm" action="socialJobJsonList">'
                '<input name="recuitType" value="11"></form>',
            )
        assert request.url.path == "/socialJobJsonList"
        fields = parse_qs(request.content.decode())
        assert fields["recuitType"] == ["11"]
        page = int(fields["pageNo"][0])
        return httpx.Response(
            200,
            json={
                "totalRowCount": 2,
                "rowsDisplayed": 1,
                "rows": [
                    {
                        "openningJobId": str(page),
                        "positionName": "金融工程岗" if page == 1 else "综合管理岗",
                        "prmLocArea": "上海" if page == 1 else "北京",
                        "deptDescr": "总行",
                        "desiredStartDt": "2026-11-25",
                    }
                ],
            },
        )

    jobs, status = fetch_source("spdb", httpx.MockTransport(handler))
    assert status["status"] == "ready" and status["count"] == 2
    assert {job["location"] for job in jobs} == {"北京", "上海"}
    assert jobs[0]["url"] == "https://job.spdb.com.cn/jobDetail?jobId=1&type=1"
