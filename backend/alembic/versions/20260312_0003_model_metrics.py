"""add_model_metrics

Revision ID: 20260312_0003
Revises: 20260310_0002
Create Date: 2026-03-12 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "20260312_0003"
down_revision: Union[str, Sequence[str], None] = "20260310_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "model_metrics",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("model_version_id", sa.Integer(), nullable=False),
        sa.Column("metric_name", sa.String(length=64), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("split_type", sa.String(length=32), nullable=True, comment="train/val/test"),
        sa.Column("epoch", sa.Integer(), nullable=True, comment="Training epoch when metric was recorded"),
        sa.Column("labels", postgresql.JSONB(astext_type=sa.Text()), nullable=True, comment="Additional labels/tags"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["model_version_id"], ["model_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_model_metrics_model_name", "model_metrics", ["model_version_id", "metric_name", "created_at"])
    op.create_index("ix_model_metrics_split", "model_metrics", ["model_version_id", "split_type", "epoch"])


def downgrade() -> None:
    op.drop_index("ix_model_metrics_split", table_name="model_metrics")
    op.drop_index("ix_model_metrics_model_name", table_name="model_metrics")
    op.drop_table("model_metrics")
