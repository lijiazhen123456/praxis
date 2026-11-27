from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select

from app.models.v0 import Evaluation, Review, StudySession, TaskAcceptance, WeeklyPlan
from app.services.common import fail, row, scoped, space_lock
from app.services.planning import plan_revisions


def review_draft(session, workspace_id, data):
    if data.week_start.weekday() != 0:
        fail("WEEK_START", "周起始必须是周一")
    try:
        timezone = ZoneInfo(data.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        fail("TIMEZONE", "时区无效")
    space_lock(session, workspace_id)
    if data.request_id is not None:
        prior = session.scalar(
            select(Review).where(
                Review.workspace_id == workspace_id,
                Review.request_id == data.request_id,
            )
        )
        if prior is not None:
            if (prior.week_start, prior.timezone) != (data.week_start, data.timezone):
                fail("REVIEW_REQUEST_CONFLICT", "此请求标识已用于其他周或时区", 409)
            return row(prior)
    start = datetime.combine(data.week_start, time.min, timezone).astimezone(UTC)
    end = datetime.combine(data.week_start + timedelta(days=7), time.min, timezone).astimezone(UTC)
    plan = session.scalar(
        select(WeeklyPlan).where(
            WeeklyPlan.workspace_id == workspace_id,
            WeeklyPlan.week_start == data.week_start,
            WeeklyPlan.timezone == data.timezone,
        )
    )
    revisions = (
        list(session.scalars(plan_revisions(session, workspace_id, plan.id))) if plan else []
    )
    confirmed_plan = None
    if revisions:
        snapshot = revisions[0].snapshot
        confirmed_plan = {
            **row(plan),
            **snapshot,
            "capacity_minutes": snapshot["draft"]["capacity_minutes"],
            "status": "confirmed",
            "version": snapshot["plan_version"] + 1,
        }
    sessions = list(
        session.scalars(
            select(StudySession).where(
                StudySession.workspace_id == workspace_id,
                StudySession.ended_at >= start,
                StudySession.ended_at < end,
            )
        )
    )
    acceptances = list(
        session.scalars(
            select(TaskAcceptance).where(
                TaskAcceptance.workspace_id == workspace_id,
                TaskAcceptance.created_at >= start,
                TaskAcceptance.created_at < end,
            )
        )
    )
    previous_revision = (
        session.scalar(
            select(func.max(Review.revision)).where(
                Review.workspace_id == workspace_id,
                Review.week_start == data.week_start,
                Review.timezone == data.timezone,
            )
        )
        or 0
    )
    # 完整快照独立于之后任务/证据修改；确认后只能创建新修订。
    review = Review(
        workspace_id=workspace_id,
        week_start=data.week_start,
        timezone=data.timezone,
        revision=previous_revision + 1,
        status="draft",
        request_id=data.request_id,
        snapshot={
            "plan": confirmed_plan,
            "plan_revisions": [row(r) for r in reversed(revisions)],
            "sessions": [row(s) for s in sessions],
            "actual_minutes": sum(s.minutes or 0 for s in sessions),
            "acceptances": [row(a) for a in acceptances],
            "accepted_count": len(acceptances),
            "captured_at": datetime.now(UTC).isoformat(),
        },
        summary="",
        next_actions=[],
    )
    session.add(review)
    session.flush()
    return row(review)


def confirm_review(session, workspace_id, review_id, data):
    space_lock(session, workspace_id)
    review = scoped(session, Review, workspace_id, review_id)
    if review.version != data.expected_version:
        fail("REVIEW_VERSION_CONFLICT", "复盘已变化，请刷新", 409)
    if review.status == "confirmed":
        fail("REVIEW_IMMUTABLE", "已确认复盘不可原地修改，请创建新修订", 409)
    if any(not action.strip() for action in data.next_actions):
        fail("ACTION_BLANK", "行动草稿不能为空")
    review.summary, review.next_actions = data.summary, data.next_actions
    review.status, review.version = "confirmed", review.version + 1
    session.flush()
    return row(review)


def evaluate(session, workspace_id, data):
    ids = [c.case_id for c in data.cases]
    if len(ids) != len(set(ids)):
        fail("CASE_DUPLICATE", "评估用例编号不能重复")
    tested = [case for case in data.cases if case.status != "na"]
    passed = sum(case.status == "pass" for case in tested)
    critical_failed = [c.case_id for c in data.cases if c.critical and c.status != "pass"]
    scores = [c.score for c in tested if c.score is not None]
    evaluation = Evaluation(
        workspace_id=workspace_id,
        title=data.title,
        dataset_version=data.dataset_version,
        cases=[c.model_dump() for c in data.cases],
        report={
            "total": len(data.cases),
            "evaluated": len(tested),
            "passed": passed,
            "failed": len(tested) - passed,
            "not_applicable": len(data.cases) - len(tested),
            "pass_rate": passed / len(tested) if tested else None,
            "mean_score": sum(scores) / len(scores) if scores else None,
            "critical_failed": critical_failed,
            "release_allowed": bool(tested) and not critical_failed and passed == len(tested),
        },
    )
    session.add(evaluation)
    session.flush()
    return row(evaluation)
