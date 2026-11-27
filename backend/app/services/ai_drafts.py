import hashlib
import json

from sqlalchemy import select

from app.models import Goal
from app.models.ai import AIDraftConfirmation
from app.repositories.tasks import TaskRepository
from app.schemas.ai import ConfirmTaskDraftsRequest
from app.schemas.tasks import TaskCreate
from app.services.common import fail, scoped, space_lock
from app.services.tasks import TaskService


def confirm_task_drafts(session, workspace_id, data: ConfirmTaskDraftsRequest):
    # 空间锁将同空间并发确认串行化；唯一约束是最后一道保护。
    space_lock(session, workspace_id)
    payload = data.model_dump(mode="json", exclude={"request_id"})
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    previous = session.scalar(
        select(AIDraftConfirmation).where(
            AIDraftConfirmation.workspace_id == workspace_id,
            AIDraftConfirmation.request_id == data.request_id,
        )
    )
    if previous:
        if previous.payload_hash != digest:
            fail("AI_CONFIRMATION_CONFLICT", "同一确认请求的内容已改变，请使用新的请求标识", 409)
        return previous.result
    run = None
    if data.run_id:
        from app.services.ai_runs import breakdown_run

        run = breakdown_run(session, workspace_id, data.run_id)
        if run.status == "confirmed":
            fail("AI_ALREADY_CONFIRMED", "该草稿已经创建任务，请查看历史结果", 409)
        if run.status != "ready" or run.version != data.expected_version:
            fail("AI_VERSION_CONFLICT", "草稿状态或版本已经改变，请重新加载", 409)
        expected_tasks = run.draft["tasks"]
        if run.goal_id != data.goal_id or expected_tasks != [
            item.model_dump(mode="json") for item in data.tasks
        ]:
            fail("AI_DRAFT_CHANGED", "请先保存编辑后的草稿再确认", 409)
    goal = scoped(session, Goal, workspace_id, data.goal_id)
    if goal.deleted_at is not None:
        fail("NOT_ACCESSIBLE", "目标不存在或不可访问", 404)
    if goal.status != "active":
        fail("GOAL_NOT_ACTIVE", "只能向进行中的目标添加任务")
    service = TaskService(TaskRepository(session, workspace_id))
    ids = []
    for draft in data.tasks:
        task = service.create(TaskCreate(goal_id=data.goal_id, **draft.model_dump()))
        ids.append(str(task.id))
    result = {"task_ids": ids, "count": len(ids)}
    session.add(
        AIDraftConfirmation(
            workspace_id=workspace_id,
            request_id=data.request_id,
            payload_hash=digest,
            result=result,
        )
    )
    if run:
        run.status = "confirmed"
        run.confirmation = result
        run.version += 1
    session.flush()
    return result
