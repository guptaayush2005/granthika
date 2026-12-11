from datetime import datetime
from decimal import Decimal
from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.models.core import PKType


class BookIssue(Base):
    __tablename__ = "book_issues"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    issue_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    copy_id: Mapped[int] = mapped_column(PKType, ForeignKey("book_copies.id"), nullable=False)
    book_id: Mapped[int] = mapped_column(PKType, ForeignKey("books.id"), nullable=False)
    member_id: Mapped[int] = mapped_column(PKType, ForeignKey("members.id"), nullable=False)
    issued_by: Mapped[int] = mapped_column(PKType, ForeignKey("users.id"), nullable=False)
    issue_date: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    due_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    return_date: Mapped[datetime | None] = mapped_column(DateTime)
    renewal_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("issued", "returned", "overdue", "lost", name="issue_status_enum"),
        default="issued",
        nullable=False,
    )
    remarks: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    copy = relationship("BookCopy")
    book = relationship("Book")
    member = relationship("Member")


class BookReturn(Base):
    __tablename__ = "book_returns"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    return_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    issue_id: Mapped[int] = mapped_column(PKType, ForeignKey("book_issues.id"), nullable=False)
    copy_id: Mapped[int] = mapped_column(PKType, ForeignKey("book_copies.id"), nullable=False)
    member_id: Mapped[int] = mapped_column(PKType, ForeignKey("members.id"), nullable=False)
    returned_by: Mapped[int] = mapped_column(PKType, ForeignKey("users.id"), nullable=False)
    return_date: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    days_overdue: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fine_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    condition_on_return: Mapped[str] = mapped_column(
        Enum("good", "damaged", "lost", name="return_condition_enum"),
        default="good",
        nullable=False,
    )
    damage_charge: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class Renewal(Base):
    __tablename__ = "renewals"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    issue_id: Mapped[int] = mapped_column(PKType, ForeignKey("book_issues.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int] = mapped_column(PKType, ForeignKey("members.id"), nullable=False)
    renewed_by: Mapped[int] = mapped_column(PKType, ForeignKey("users.id"), nullable=False)
    previous_due_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    new_due_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    renewal_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    renewed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255))


class Reservation(Base):
    __tablename__ = "reservations"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    reservation_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    book_id: Mapped[int] = mapped_column(PKType, ForeignKey("books.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int] = mapped_column(PKType, ForeignKey("members.id", ondelete="CASCADE"), nullable=False)
    copy_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("book_copies.id", ondelete="SET NULL"))
    queue_position: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("waiting", "ready", "fulfilled", "cancelled", "expired", name="res_status_enum"),
        default="waiting",
        nullable=False,
    )
    reserved_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    notes: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    book = relationship("Book")
    member = relationship("Member")


class Fine(Base):
    __tablename__ = "fines"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    fine_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    member_id: Mapped[int] = mapped_column(PKType, ForeignKey("members.id"), nullable=False)
    issue_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("book_issues.id", ondelete="SET NULL"))
    return_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("book_returns.id", ondelete="SET NULL"))
    fine_type: Mapped[str] = mapped_column(
        Enum("overdue", "damage", "lost", "membership", "other", name="fine_type_enum"),
        default="overdue",
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    waived_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    balance_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("unpaid", "partial", "paid", "waived", name="fine_status_enum"),
        default="unpaid",
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(String(255))
    waived_by: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="SET NULL"))
    waiver_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    member = relationship("Member")
    payments: Mapped[list["FinePayment"]] = relationship(back_populates="fine", cascade="all, delete-orphan")


class FinePayment(Base):
    __tablename__ = "fine_payments"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    receipt_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    fine_id: Mapped[int] = mapped_column(PKType, ForeignKey("fines.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int] = mapped_column(PKType, ForeignKey("members.id"), nullable=False)
    collected_by: Mapped[int] = mapped_column(PKType, ForeignKey("users.id"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(
        Enum("cash", "card", "upi", "online", "bank_transfer", name="pay_method_enum"),
        default="cash",
        nullable=False,
    )
    transaction_ref: Mapped[str | None] = mapped_column(String(120))
    payment_date: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    fine: Mapped["Fine"] = relationship(back_populates="payments")
