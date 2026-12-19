from datetime import datetime
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.core import PKType


class UserProfile(Base):
    """Extended personal library profile & account preferences isolated per user."""

    __tablename__ = "user_profiles"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    roll_number: Mapped[str | None] = mapped_column(String(80))
    branch_name: Mapped[str | None] = mapped_column(String(120))
    academic_year: Mapped[str | None] = mapped_column(String(60))
    bio: Mapped[str | None] = mapped_column(Text)
    preferred_language: Mapped[str] = mapped_column(String(40), default="English", nullable=False)
    interests: Mapped[str | None] = mapped_column(String(255))
    reading_goal_books: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    email_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_reading_activity: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="personal_profile")


class OtpVerification(Base):
    """Hashed 6-digit OTP verification records with expiry, attempt limits, and resend cooldown."""

    __tablename__ = "otp_verifications"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    email: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(
        Enum("register", "reset_password", "login", name="otp_purpose"),
        default="register",
        nullable=False,
    )
    otp_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    resend_available_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class ReadingHistory(Base):
    """Per-user reading progress and history across physical & digital titles."""

    __tablename__ = "reading_history"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("books.id", ondelete="SET NULL"), nullable=True
    )
    digital_resource_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("digital_resources.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    author_names: Mapped[str | None] = mapped_column(String(255))
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("reading", "completed", "borrowed", name="reading_status"),
        default="reading",
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text)
    last_read_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class SavedBook(Base):
    """Private per-user saved/bookmarked books and digital resources."""

    __tablename__ = "saved_books"
    __table_args__ = (
        UniqueConstraint("user_id", "book_id", name="uq_saved_user_book"),
        UniqueConstraint("user_id", "digital_resource_id", name="uq_saved_user_digital"),
    )

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    book_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("books.id", ondelete="CASCADE"), nullable=True
    )
    digital_resource_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("digital_resources.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    author_names: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class UserSession(Base):
    """Server-side persistent login session with refresh token rotation & instant admin revocation."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    revoked_reason: Mapped[str | None] = mapped_column(String(60), nullable=True)
    revoked_by: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
