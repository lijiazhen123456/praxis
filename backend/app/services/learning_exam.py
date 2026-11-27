"""Server-timed assessments and durable item-level feedback for learning plans."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field

from app.models.ai import AIRun
from app.services.common import fail
from app.services.learning_plans import PROMPT_VERSION, StrictModel, owned, review_day


class ExamStart(StrictModel):
    mode: Literal["diagnostic", "mock"]
    minutes: Literal[5, 10, 15, 30]
    draft_run_id: UUID | None = None


class ExamAnswer(StrictModel):
    item: int = Field(ge=0, le=23)
    option: int = Field(ge=0, le=3)


class ReviewResult(StrictModel):
    remembered: bool


def get_cycle(plan):
    return deepcopy((plan.progress or {}).get("exam_cycle", {}))


def persist(session, plan, cycle):
    plan.progress = {**plan.progress, "exam_cycle": deepcopy(cycle)}
    session.flush()


def finish(session, context, plan, cycle, attempt):
    if attempt.get("result"):
        return
    today = review_day(session, context.user_id)
    wrong = dict(cycle.get("wrong", {}))
    results = []
    for index, item in enumerate(attempt["items"]):
        selected = attempt["answers"].get(str(index))
        correct = selected == item["correct"]
        results.append({**item, "selected": selected, "passed": correct})
        if not correct:
            key = sha256(item["question"].encode()).hexdigest()
            prior = wrong.get(key, {})
            wrong[key] = {
                **item,
                "reason": "未作答" if selected is None else "选择错误",
                "due": str(today + timedelta(days=1)),
                "interval": 1,
                "misses": prior.get("misses", 0) + 1,
            }
    attempt["result"] = results
    cycle["wrong"] = wrong
    cycle["history"] = [{**summary(attempt), "items": results}, *cycle.get("history", [])][:20]
    persist(session, plan, cycle)


def summary(attempt):
    result = attempt["result"]
    by_topic = {}
    for item in result:
        counts = by_topic.setdefault(item["module"], {"correct": 0, "total": 0})
        counts["correct"] += int(item["passed"])
        counts["total"] += 1
    return {
        "id": attempt["id"],
        "mode": attempt["mode"],
        "deadline": attempt["deadline"],
        "correct": sum(item["passed"] for item in result),
        "total": len(result),
        "weak": sorted({item["module"] for item in result if not item["passed"]}),
        "by_topic": by_topic,
    }


def operation(session, context, plan_id, action, body=None, attempt_id=None):
    import random

    plan = owned(session, context, plan_id, True)
    if plan.kind != "exam":
        fail("EXAM_KIND", "仅考试计划支持模考")
    cycle = get_cycle(plan)
    attempt = cycle.get("attempt")
    if attempt_id is not None and (not attempt or attempt["id"] != attempt_id):
        fail("EXAM_ATTEMPT_CHANGED", "考试场次已更新，请刷新", 409)
    now = datetime.now(UTC)
    if attempt and not attempt.get("result") and now >= datetime.fromisoformat(attempt["deadline"]):
        finish(session, context, plan, cycle, attempt)
    if action == "start" and (not attempt or attempt.get("result")):
        curriculum = plan.curriculum or {}
        if body.draft_run_id:
            draft = session.get(AIRun, body.draft_run_id)
            if (
                body.mode != "diagnostic"
                or not draft
                or draft.status != "ready"
                or draft.prompt_version != PROMPT_VERSION
                or draft.workspace_id != plan.workspace_id
                or draft.actor_id != plan.actor_id
                or draft.input.get("plan_id") != str(plan.id)
                or draft.input.get("plan_version") != plan.version
                or draft.input.get("payload", {}).get("stage_index") is not None
            ):
                fail("EXAM_DRAFT_UNAVAILABLE", "诊断草稿不可用", 409)
            curriculum = draft.result
        pool = [
            (stage["title"], question)
            for stage in curriculum.get("stages", [])
            for question in stage["questions"]
            if not question.get("study_only")
        ]
        unique = {question["reference"]: (stage, question) for stage, question in pool}
        if len(unique) < 2:
            fail("EXAM_BANK_SMALL", "至少需要两道参考答案不同的练习题")
        items = []
        rng = random.SystemRandom()
        count = 6 if body.mode == "diagnostic" else 24
        references = list(unique)
        for stage, question in rng.sample(list(unique.values()), min(count, len(unique))):
            reference = question["reference"]
            options = [
                reference,
                *rng.sample(
                    [item for item in references if item != reference], min(3, len(references) - 1)
                ),
            ]
            rng.shuffle(options)
            items.append(
                {
                    "module": question.get("knowledge_point") or question.get("module") or stage,
                    "question": question["question"],
                    "options": options,
                    "correct": options.index(reference),
                }
            )
        attempt = {
            "id": str(uuid4()),
            "mode": body.mode,
            "deadline": (now + timedelta(minutes=body.minutes)).isoformat(),
            "items": items,
            "answers": {},
        }
        cycle["attempt"] = attempt
        persist(session, plan, cycle)
    if action == "answer" and attempt and not attempt.get("result"):
        if body.item >= len(attempt["items"]) or body.option >= len(
            attempt["items"][body.item]["options"]
        ):
            fail("EXAM_INVALID_ANSWER", "题目或选项不存在")
        attempt["answers"][str(body.item)] = body.option
        persist(session, plan, cycle)
    if action == "submit" and attempt and not attempt.get("result"):
        finish(session, context, plan, cycle, attempt)
    visible = None
    if attempt:
        visible = {**attempt}
        visible["items"] = [
            {key: value for key, value in item.items() if key != "correct"}
            for item in attempt["items"]
        ]
    return {"attempt": visible, "history": cycle.get("history", []), "server_now": now.isoformat()}


def wrong_items(session, context, plan_id):
    plan = owned(session, context, plan_id)
    today = str(review_day(session, context.user_id))
    rows = get_cycle(plan).get("wrong", {})
    return [{"key": key, **item} for key, item in rows.items() if item["due"] <= today]


def review_wrong(session, context, plan_id, key, body):
    plan = owned(session, context, plan_id, True)
    cycle = get_cycle(plan)
    item = cycle.get("wrong", {}).get(key)
    if not item:
        fail("EXAM_WRONG_MISSING", "错题不存在", 404)
    days = min(30, item["interval"] * 2) if body.remembered else 1
    item["interval"] = days
    item["due"] = str(review_day(session, context.user_id) + timedelta(days=days))
    persist(session, plan, cycle)
    return wrong_items(session, context, plan_id)
