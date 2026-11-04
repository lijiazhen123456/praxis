"""extend goal constraints

Revision ID: f22cfd3112bd
Revises: 26a2bc8ed59c
Create Date: 2026-10-29 15:02:03.478339

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f22cfd3112bd'
down_revision: Union[str, Sequence[str], None] = '26a2bc8ed59c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # op.f() 必须写在函数里（模块导入时 op 代理尚未建立），
    # 作用是声明“这个名字已经是最终名字”，不再套 ck_%(table_name)s_%(constraint_name)s。
    op.drop_constraint(
        op.f("ck_goals_status_valid"),
        "goals",
        schema="app",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_goals_status_valid"),
        "goals",
        "status IN ('active', 'paused', 'completed', 'archived')",
        schema="app",
    )
    op.create_check_constraint(
        op.f("ck_goals_description_length"),
        "goals",
        "char_length(description) <= 2000",
        schema="app",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_goals_description_length"),
        "goals",
        schema="app",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_goals_status_valid"),
        "goals",
        schema="app",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_goals_status_valid"),
        "goals",
        "status IN ('active', 'completed', 'archived')",
        schema="app",
    )
