from sqlalchemy import func, select

from app.models import Goal, Task, TaskTransition
from app.models.v0 import ArtifactVersion, CustomSkill, Evidence, GoalSkill, Rating, TaskAcceptance
from app.services.common import fail, row, scoped, space_lock, task_for
from app.services.objects import LocalObjectStore

SKILLS = {
    "C01": "业务问题发现",
    "C02": "需求与范围",
    "C03": "数据工程",
    "C04": "应用与接口工程",
    "C05": "模型与提示",
    "C06": "检索与知识工程",
    "C07": "代理与工作流",
    "C08": "产品交互",
    "C09": "评估与质量",
    "C10": "部署与运维",
    "C11": "权限与安全",
    "C12": "成本与性能",
    "C13": "演示与交接",
    "C14": "故障处理",
    "C15": "证据与复盘",
    "C16": "价值验证",
}


def validate_skill(session, workspace_id, code):
    if code in SKILLS:
        return
    custom = session.scalar(
        select(CustomSkill).where(
            CustomSkill.workspace_id == workspace_id,
            CustomSkill.code == code,
            CustomSkill.archived.is_(False),
        )
    )
    if custom is None:
        fail("SKILL_UNKNOWN", "技能不存在或已归档")


def artifact(session, workspace_id, title, summary, *, uri=None, content=None, previous_id=None):
    space_lock(session, workspace_id)
    previous = scoped(session, ArtifactVersion, workspace_id, previous_id) if previous_id else None
    if previous:
        revision = (
            session.scalar(
                select(func.max(ArtifactVersion.revision)).where(
                    ArtifactVersion.workspace_id == workspace_id,
                    ArtifactVersion.artifact_id == previous.artifact_id,
                )
            )
            + 1
        )
        artifact_id = previous.artifact_id
    else:
        from uuid import uuid4

        artifact_id, revision = uuid4(), 1
    key, sha = (
        LocalObjectStore().put(workspace_id, content) if content is not None else (None, None)
    )
    version = ArtifactVersion(
        workspace_id=workspace_id,
        artifact_id=artifact_id,
        revision=revision,
        title=title,
        summary=summary,
        uri=uri,
        object_key=key,
        sha256=sha,
        sensitivity="private",
    )
    session.add(version)
    session.flush()
    # 文件先写；数据库失败时可能留下无引用文件，由受控清理脚本回收。
    return row(version)


def attach(session, workspace_id, data):
    space_lock(session, workspace_id)
    task = task_for(session, workspace_id, data.task_id)
    if task.status == "archived":
        fail("TASK_ARCHIVED", "归档任务不能追加证据")
    scoped(session, ArtifactVersion, workspace_id, data.artifact_version_id)
    evidence = session.scalar(
        select(Evidence).where(
            Evidence.workspace_id == workspace_id,
            Evidence.task_id == data.task_id,
            Evidence.artifact_version_id == data.artifact_version_id,
        )
    )
    if evidence is None:
        evidence = Evidence(
            workspace_id=workspace_id,
            task_id=data.task_id,
            artifact_version_id=data.artifact_version_id,
            run_result=data.run_result,
        )
        session.add(evidence)
        session.flush()
    return row(evidence)


def valid_evidence(session, workspace_id, task_id):
    records = list(
        session.scalars(
            select(Evidence).where(
                Evidence.workspace_id == workspace_id, Evidence.task_id == task_id
            )
        )
    )
    for item in records:
        version = scoped(session, ArtifactVersion, workspace_id, item.artifact_version_id)
        if version.object_key:
            LocalObjectStore().read(version.object_key, version.sha256)
    return records


def accept(session, workspace_id, user_id, task_id, data):
    space_lock(session, workspace_id)
    previous = session.scalar(
        select(TaskAcceptance).where(
            TaskAcceptance.workspace_id == workspace_id,
            TaskAcceptance.command_key == data.command_key,
        )
    )
    if previous:
        signature = {
            "checks": data.checks,
            "evidence_ids": [str(i) for i in data.evidence_ids],
            "reason": data.reason,
            "expected_version": data.expected_version,
        }
        if previous.task_id != task_id or previous.snapshot["command"] != signature:
            fail("IDEMPOTENCY_CONFLICT", "同一请求键不能用于不同验收内容", 409)
        return row(previous)
    task = task_for(session, workspace_id, task_id)
    if task.version != data.expected_version:
        fail("TASK_VERSION_CONFLICT", "任务已变化，请刷新", 409)
    if task.status != "pending_acceptance":
        fail("TASK_NOT_PENDING", "只有待验收任务才能正式验收")
    if not task.acceptance or len(data.checks) != len(task.acceptance) or not all(data.checks):
        fail("CHECKS_REQUIRED", "必须逐条确认所有验收条件")
    records = {item.id: item for item in valid_evidence(session, workspace_id, task_id)}
    if not all(item in records for item in data.evidence_ids):
        fail("EVIDENCE_NOT_ACCESSIBLE", "证据不存在或不属于当前任务", 404)
    command = {
        "checks": data.checks,
        "evidence_ids": [str(i) for i in data.evidence_ids],
        "reason": data.reason,
        "expected_version": data.expected_version,
    }
    acceptance = TaskAcceptance(
        workspace_id=workspace_id,
        task_id=task_id,
        actor_id=user_id,
        reason=data.reason,
        command_key=data.command_key,
        snapshot={
            "command": command,
            "criteria": task.acceptance,
            "evidence": [row(records[item]) for item in data.evidence_ids],
        },
    )
    task.status = "done"
    task.remaining_minutes = 0
    task.version += 1
    session.add(acceptance)
    session.add(
        TaskTransition(
            workspace_id=workspace_id,
            task_id=task_id,
            actor_id=user_id,
            from_status="pending_acceptance",
            to_status="done",
            task_version=task.version,
            reason=data.reason,
        )
    )
    session.flush()
    return row(acceptance)


def skill_gap(session, workspace_id, goal_id):
    scoped(session, Goal, workspace_id, goal_id)
    result = []
    for item in session.scalars(
        select(GoalSkill).where(
            GoalSkill.workspace_id == workspace_id, GoalSkill.goal_id == goal_id
        )
    ):
        latest = session.scalar(
            select(Rating)
            .join(Evidence, Evidence.id == Rating.evidence_id)
            .join(Task, Task.id == Evidence.task_id)
            .where(
                Rating.workspace_id == workspace_id,
                Evidence.workspace_id == workspace_id,
                Task.workspace_id == workspace_id,
                Task.goal_id == goal_id,
                Rating.skill_code == item.skill_code,
            )
            .order_by(Rating.created_at.desc(), Rating.id.desc())
            .limit(1)
        )
        result.append(
            row(item)
            | {
                "verified_level": latest.level if latest else None,
                "gap": max(0, item.target_level - latest.level) if latest else None,
            }
        )
    return result
