from app.errors import AppError

TRANSITIONS = {
    "todo": {"doing", "archived"},
    "doing": {"blocked", "pending_acceptance", "archived"},
    "blocked": {"doing", "archived"},
    "pending_acceptance": {"doing", "archived"},
    "done": {"doing", "archived"},
    "archived": set(),
}


def validate_transition(current: str, target: str, reason: str) -> None:
    if target == "done":
        raise AppError(
            code="TASK_ACCEPTANCE_REQUIRED", message="任务完成必须经过证据验收", status_code=422
        )
    if target not in TRANSITIONS.get(current, set()):
        raise AppError(
            code="INVALID_TASK_TRANSITION", message="当前任务状态不允许此操作", status_code=422
        )
    if (target in {"blocked", "archived"} or current == "done") and not reason.strip():
        raise AppError(
            code="TASK_REASON_REQUIRED",
            message="阻塞、归档或重新打开任务必须填写原因",
            status_code=422,
        )
