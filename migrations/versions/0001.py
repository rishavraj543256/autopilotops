"""Persist demo sessions, results, and approved synthetic orders."""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None


def upgrade():
    op.create_table("demo_sessions",
                    sa.Column("digest", sa.String(64), primary_key=True),
                    sa.Column("expires", sa.Integer(), nullable=False),
                    sa.Column("remaining", sa.Integer(), nullable=False))
    op.create_index("ix_demo_sessions_expires", "demo_sessions", ["expires"])
    op.create_table("runs",
                    sa.Column("id", sa.String(32), primary_key=True),
                    sa.Column("owner", sa.String(64), sa.ForeignKey("demo_sessions.digest", ondelete="CASCADE"), nullable=False),
                    sa.Column("status", sa.String(32), nullable=False),
                    sa.Column("details", sa.JSON(), nullable=False),
                    sa.Column("artifact", sa.LargeBinary()))
    op.create_index("ix_runs_owner", "runs", ["owner"])
    op.create_table("synthetic_orders",
                    sa.Column("run_id", sa.String(32), sa.ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True),
                    sa.Column("sku", sa.String(16), nullable=False),
                    sa.Column("quantity", sa.Integer(), nullable=False))


def downgrade():
    op.drop_table("synthetic_orders")
    op.drop_table("runs")
    op.drop_table("demo_sessions")
