"""Private routine/template library and user foods; snapshots stay independent."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("foods", sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id")))
    op.create_index("ix_foods_user_id", "foods", ["user_id"])
    op.add_column("workout_sessions", sa.Column("routine_snapshot", sa.JSON()))
    op.add_column("planned_meals", sa.Column("template_snapshot", sa.JSON()))
    for name in ["workout_routines", "meal_templates"]:
        op.create_table(
            name,
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column(
                "title",
                sa.String(120 if name == "workout_routines" else 200),
                nullable=False,
            ),
            sa.Column("content", sa.JSON(), nullable=False),
            sa.Column("deleted_at", sa.DateTime(timezone=True)),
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
        op.create_index("ix_" + name + "_user_id", name, ["user_id"])


def downgrade():
    db = op.get_bind()
    checks = [
        "SELECT 1 FROM workout_routines",
        "SELECT 1 FROM meal_templates",
        "SELECT 1 FROM foods WHERE user_id IS NOT NULL",
        "SELECT 1 FROM workout_sessions WHERE routine_snapshot IS NOT NULL",
        "SELECT 1 FROM planned_meals WHERE template_snapshot IS NOT NULL",
    ]
    if any(db.scalar(sa.text("SELECT EXISTS (" + q + ")")) for q in checks):
        raise RuntimeError(
            "Reusable data exists; retain schema and compatible code or restore a verified backup."
        )
    for name in ["meal_templates", "workout_routines"]:
        op.drop_table(name)
    op.drop_column("planned_meals", "template_snapshot")
    op.drop_column("workout_sessions", "routine_snapshot")
    op.drop_index("ix_foods_user_id", table_name="foods")
    op.drop_column("foods", "user_id")
