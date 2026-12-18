"""Add is_permanent_active and access_expires_at for 24h temporary access & admin activation timeline

Revision ID: 20261218_0003
Revises: 20261218_0002
Create Date: 2026-12-18
"""

from alembic import op
import sqlalchemy as sa


revision = "20261218_0003"
down_revision = "20261218_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "users" in set(inspector.get_table_names()):
        cols = {c["name"] for c in inspector.get_columns("users")}
        if "is_permanent_active" not in cols:
            op.add_column(
                "users",
                sa.Column("is_permanent_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            )
        if "access_expires_at" not in cols:
            op.add_column("users", sa.Column("access_expires_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "access_expires_at")
    op.drop_column("users", "is_permanent_active")
