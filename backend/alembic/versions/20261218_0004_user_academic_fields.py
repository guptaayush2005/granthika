"""Add roll_number, branch_name, academic_year to user_profiles

Revision ID: 20261218_0004
Revises: 20261218_0003
Create Date: 2026-12-18
"""

from alembic import op
import sqlalchemy as sa


revision = "20261218_0004"
down_revision = "20261218_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "user_profiles" in set(inspector.get_table_names()):
        cols = {c["name"] for c in inspector.get_columns("user_profiles")}
        if "roll_number" not in cols:
            op.add_column("user_profiles", sa.Column("roll_number", sa.String(80), nullable=True))
        if "branch_name" not in cols:
            op.add_column("user_profiles", sa.Column("branch_name", sa.String(120), nullable=True))
        if "academic_year" not in cols:
            op.add_column("user_profiles", sa.Column("academic_year", sa.String(60), nullable=True))


def downgrade() -> None:
    op.drop_column("user_profiles", "academic_year")
    op.drop_column("user_profiles", "branch_name")
    op.drop_column("user_profiles", "roll_number")
