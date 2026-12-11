from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.models.core import PKType


class MembershipCategory(Base):
    __tablename__ = "membership_categories"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    max_books: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    loan_days: Mapped[int] = mapped_column(Integer, default=14, nullable=False)
    max_renewals: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    fine_per_day: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("2.00"), nullable=False)
    max_fine_limit: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("500.00"), nullable=False)
    reservation_limit: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    validity_months: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    members: Mapped[list["Member"]] = relationship(back_populates="category")


class Member(Base):
    __tablename__ = "members"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="SET NULL"), unique=True)
    member_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    barcode: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    qr_code_path: Mapped[str | None] = mapped_column(String(255))
    category_id: Mapped[int] = mapped_column(PKType, ForeignKey("membership_categories.id"), nullable=False)
    library_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("libraries.id", ondelete="SET NULL"))
    branch_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("branches.id", ondelete="SET NULL"))
    department_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("departments.id", ondelete="SET NULL"))
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    enrollment_number: Mapped[str | None] = mapped_column(String(80))
    course: Mapped[str | None] = mapped_column(String(120))
    designation: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30))
    address: Mapped[str | None] = mapped_column(Text)
    photo_url: Mapped[str | None] = mapped_column(String(255))
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("active", "suspended", "expired", "cancelled", "pending", name="member_status"),
        default="active",
        nullable=False,
    )
    max_books_override: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    user = relationship("User", back_populates="member_profile")
    category: Mapped["MembershipCategory"] = relationship(back_populates="members")
    department = relationship("Department")
