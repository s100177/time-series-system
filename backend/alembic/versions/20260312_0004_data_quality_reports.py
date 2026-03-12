"""add_data_quality_reports

Revision ID: 20260312_0004
Revises: 20260312_0003
Create Date: 2026-03-12 20:05:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "20260312_0004"
down_revision: Union[str, Sequence[str], None] = "20260312_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "data_quality_reports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset_version_id", sa.Integer(), nullable=False),
        sa.Column("report_type", sa.String(length=64), nullable=False, comment="completeness/uniqueness/freshness/accuracy"),
        sa.Column("overall_score", sa.Float(), nullable=True, comment="0-1 quality score"),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment="Detailed quality metrics"),
        sa.Column("issues", postgresql.JSONB(astext_type=sa.Text()), nullable=True, comment="Detected data quality issues"),
        sa.Column("recommendations", postgresql.JSONB(astext_type=sa.Text()), nullable=True, comment="Suggested fixes"),
        sa.Column("row_count", sa.Integer(), nullable=True, comment="Total rows analyzed"),
        sa.Column("analyzed_columns", postgresql.ARRAY(sa.String()), nullable=True, comment="Columns included in analysis"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_quality_reports_dataset", "data_quality_reports", ["dataset_version_id", "report_type", "created_at"])
    op.create_index("ix_quality_reports_score", "data_quality_reports", ["dataset_version_id", "overall_score"])


def downgrade() -> None:
    op.drop_index("ix_quality_reports_score", table_name="data_quality_reports")
    op.drop_index("ix_quality_reports_dataset", table_name="data_quality_reports")
    op.drop_table("data_quality_reports")
