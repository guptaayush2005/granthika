"""Add Google OAuth fields, user_profiles, otp_verifications, reading_history, saved_books

Revision ID: 20261218_0002
Revises:
Create Date: 2026-12-18
"""

from alembic import op
import sqlalchemy as sa


revision = "20261218_0002"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "users" in existing_tables:
        user_cols = {c["name"] for c in inspector.get_columns("users")}
        if "google_sub" not in user_cols:
            op.add_column("users", sa.Column("google_sub", sa.String(255), nullable=True))
            op.create_unique_constraint("uq_users_google_sub", "users", ["google_sub"])
        if "auth_provider" not in user_cols:
            op.add_column(
                "users",
                sa.Column("auth_provider", sa.String(30), server_default="local", nullable=False),
            )

    if "user_profiles" not in existing_tables:
        op.create_table(
            "user_profiles",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False),
            sa.Column("bio", sa.Text(), nullable=True),
            sa.Column("preferred_language", sa.String(40), server_default="English", nullable=False),
            sa.Column("interests", sa.String(255), nullable=True),
            sa.Column("reading_goal_books", sa.Integer(), server_default="12", nullable=False),
            sa.Column("email_notifications", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("show_reading_activity", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        )

    if "otp_verifications" not in existing_tables:
        op.create_table(
            "otp_verifications",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("email", sa.String(150), nullable=False),
            sa.Column("purpose", sa.Enum("register", "reset_password", "login", name="otp_purpose"), server_default="register", nullable=False),
            sa.Column("otp_hash", sa.String(255), nullable=False),
            sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
            sa.Column("max_attempts", sa.Integer(), server_default="5", nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("resend_available_at", sa.DateTime(), nullable=False),
            sa.Column("consumed_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("idx_otp_email_purpose", "otp_verifications", ["email", "purpose"])

    if "reading_history" not in existing_tables:
        op.create_table(
            "reading_history",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("book_id", sa.BigInteger(), sa.ForeignKey("books.id", ondelete="SET NULL"), nullable=True),
            sa.Column("digital_resource_id", sa.BigInteger(), sa.ForeignKey("digital_resources.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(300), nullable=False),
            sa.Column("author_names", sa.String(255), nullable=True),
            sa.Column("progress_percent", sa.Integer(), server_default="0", nullable=False),
            sa.Column("status", sa.Enum("reading", "completed", "borrowed", name="reading_status"), server_default="reading", nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("last_read_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("idx_rh_user", "reading_history", ["user_id"])

    if "saved_books" not in existing_tables:
        op.create_table(
            "saved_books",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("book_id", sa.BigInteger(), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=True),
            sa.Column("digital_resource_id", sa.BigInteger(), sa.ForeignKey("digital_resources.id", ondelete="CASCADE"), nullable=True),
            sa.Column("title", sa.String(300), nullable=False),
            sa.Column("author_names", sa.String(255), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("user_id", "book_id", name="uq_saved_user_book"),
            sa.UniqueConstraint("user_id", "digital_resource_id", name="uq_saved_user_digital"),
        )
        op.create_index("idx_sb_user", "saved_books", ["user_id"])


def downgrade() -> None:
    op.drop_table("saved_books")
    op.drop_table("reading_history")
    op.drop_table("otp_verifications")
    op.drop_table("user_profiles")
