"""Keep deletions and private before/after correction history."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    for table in ["events", "workout_sets", "meal_logs"]:
        op.add_column(table, sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.create_table(
        "resource_changes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("resource_type", sa.String(40), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.String(20), nullable=False),
        sa.Column("before", sa.JSON(), nullable=False),
        sa.Column("after", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_resource_changes_user_id", "resource_changes", ["user_id"])
    op.create_index(
        "ix_resource_changes_resource_id", "resource_changes", ["resource_id"]
    )


def downgrade():
    connection = op.get_bind()
    if connection.scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM resource_changes)")
    ) or any(
        connection.scalar(
            sa.text(
                f"SELECT EXISTS (SELECT 1 FROM {table} WHERE deleted_at IS NOT NULL)"
            )
        )
        for table in ["events", "workout_sets", "meal_logs"]
    ):
        raise RuntimeError(
            "Correction history exists. Retain schema 0003 and correction-aware code, or restore a verified backup; do not resurrect deleted data."
        )
    op.drop_table("resource_changes")
    for table in ["events", "workout_sets", "meal_logs"]:
        op.drop_column(table, "deleted_at")
