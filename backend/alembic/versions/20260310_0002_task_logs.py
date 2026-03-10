"""add_task_logs

Revision ID: 20260310_0002
Revises: 20260310_0001
Create Date: 2026-03-10 12:40:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "20260310_0002"
down_revision: Union[str, Sequence[str], None] = "20260310_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_run_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False, server_default="info"),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["task_run_id"], ["task_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_task_logs_task_created_at", "task_logs", ["task_run_id", "created_at"], unique=False)
    op.create_index("ix_task_logs_level_created_at", "task_logs", ["level", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_task_logs_level_created_at", table_name="task_logs")
    op.drop_index("ix_task_logs_task_created_at", table_name="task_logs")
    op.drop_table("task_logs")
