"""交互式体验也通过同一账本和预算，不直接绕过应用调用模型。"""

import json

from sqlalchemy import select

from app.config import get_settings
from app.db import BackgroundSession
from app.models import Membership
from scripts.evaluate_ai_breakdown import evaluate_case


def main():
    settings = get_settings()
    with BackgroundSession() as session:
        spaces = list(
            session.scalars(
                select(Membership.workspace_id).where(Membership.user_id == settings.local_user_id)
            )
        )
    if len(spaces) != 1:
        print("请先配置本机用户；多个空间时使用前端页面选择空间。")
        return
    goal = input("学习目标：").strip()
    background = input("当前基础：").strip()
    try:
        hours = int(input("每周小时（1～40）："))
        weeks = int(input("计划周数（1～12）："))
    except ValueError:
        print("请输入整数。")
        return
    if not goal or not background or not 1 <= hours <= 40 or not 1 <= weeks <= 12:
        print("请检查目标、基础和时间范围。")
        return
    if input("是否同意外发本次输入并真实调用模型？输入yes：") != "yes":
        return
    report = evaluate_case(
        spaces[0],
        settings.local_user_id,
        {
            "id": "interactive",
            "goal": goal,
            "background": background,
            "weekly_hours": hours,
            "weeks": weeks,
        },
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
