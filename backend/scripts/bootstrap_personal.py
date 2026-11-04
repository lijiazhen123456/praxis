import argparse
import json

from sqlalchemy.exc import SQLAlchemyError

from app.db import SessionLocal, engine
from app.services.bootstrap import bootstrap_personal


class DryRunRollback(Exception):
    """主动触发回滚，用于验证事务边界。"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="初始化个人用户、默认空间及 owner 成员关系",
    )

    parser.add_argument("--email", required=True)
    parser.add_argument("--display-name", default="学习者")
    parser.add_argument("--workspace-name", default="个人成长空间")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="执行完整初始化后回滚，不保留任何修改",
    )

    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        with SessionLocal.begin() as session:
            result = bootstrap_personal(
                session,
                email=args.email,
                display_name=args.display_name,
                workspace_name=args.workspace_name,
            )

            if args.dry_run:
                raise DryRunRollback

        # 只有退出事务并成功提交后，才输出成功结果。
        print(
            json.dumps(
                {
                    "user_id": str(result.user_id),
                    "workspace_id": str(result.workspace_id),
                    "membership_id": str(result.membership_id),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    except DryRunRollback:
        print("试运行完成：事务已回滚，没有保存任何修改。")
        return 0

    except ValueError as exc:
        print(f"初始化失败：{exc}")
        return 1

    except SQLAlchemyError:
        print("初始化失败：数据库操作异常，事务已回滚。请检查连接、迁移和权限。")
        return 1

    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
