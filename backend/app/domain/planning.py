"""可独立测试的确定性排程。前置先于优先级，默认20%缓冲。"""

from app.errors import AppError


def topological(tasks: dict, edges: list[tuple[str, str]]) -> list[str]:
    dependencies = {key: [] for key in tasks}
    for child, parent in edges:
        if child in tasks and parent in tasks:
            dependencies[child].append(parent)
    visited, active, order = set(), [], []

    def visit(key):
        if key in active:
            path = active[active.index(key) :] + [key]
            raise AppError(
                code="DEPENDENCY_CYCLE",
                message="依赖存在环路：" + " → ".join(path),
                status_code=422,
            )
        if key in visited:
            return
        active.append(key)
        for parent in sorted(dependencies[key]):
            visit(parent)
        active.pop()
        visited.add(key)
        order.append(key)

    for key in sorted(
        tasks,
        key=lambda k: (
            tasks[k]["priority"],
            tasks[k].get("due_date") or "9999-12-31",
            tasks[k]["created_at"],
            k,
        ),
    ):
        visit(key)
    return order


def generate(
    tasks: dict,
    edges: list[tuple[str, str]],
    budget: int,
    buffer_percent: int = 20,
    previous: list[str] | None = None,
) -> dict:
    order = topological(tasks, edges)
    capacity = budget * (100 - buffer_percent) // 100
    selected, excluded, warnings = [], [], []
    dependencies = {key: set() for key in tasks}
    for child, parent in edges:
        if child in dependencies:
            dependencies[child].add(parent)
    used = 0
    pinned = {
        key
        for key in (previous or [])
        if key in tasks and tasks[key]["status"] in {"done", "doing"}
    }
    # 已开始任务优先保留；完成项保留历史但不占未来容量。
    for key in order:
        if key in pinned or tasks[key]["status"] == "doing":
            selected.append(key)
            used += 0 if tasks[key]["status"] == "done" else tasks[key]["remaining_minutes"]
    for key in order:
        task = tasks[key]
        if key in selected or task["status"] in {"done", "archived"}:
            continue
        if task["status"] in {"blocked", "pending_acceptance"}:
            excluded.append({"task_id": key, "reason": "任务阻塞或等待验收"})
            continue
        missing = [
            parent
            for parent in dependencies[key]
            if parent not in tasks or (tasks[parent]["status"] != "done" and parent not in selected)
        ]
        if missing:
            excluded.append({"task_id": key, "reason": "前置任务未排入或不可用"})
            continue
        minutes = task["remaining_minutes"]
        if minutes > 240:
            warnings.append({"task_id": key, "reason": "任务超过4小时，建议拆分"})
        if used + minutes > capacity:
            excluded.append({"task_id": key, "reason": "剩余时间预算不足"})
            continue
        selected.append(key)
        used += minutes
    violations = ["进行中任务已超过容量，请调整范围或预算"] if used > capacity else []
    return {
        "algorithm": "deterministic-v1",
        "selected": selected,
        "candidates": excluded,
        "warnings": warnings,
        "violations": violations,
        "capacity_minutes": capacity,
        "used_minutes": used,
    }
