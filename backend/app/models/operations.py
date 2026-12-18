from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import BigInteger, Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.models.core import PKType


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_person: Mapped[str | None] = mapped_column(String(150))
    email: Mapped[str | None] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(30))
    address: Mapped[str | None] = mapped_column(Text)
    gst_number: Mapped[str | None] = mapped_column(String(50))
    bank_details: Mapped[str | None] = mapped_column(Text)
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), default=Decimal("5.00"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class PurchaseRequest(Base):
    __tablename__ = "purchase_requests"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    request_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    requested_by: Mapped[int] = mapped_column(PKType, ForeignKey("users.id"), nullable=False)
    department_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("departments.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    author_names: Mapped[str | None] = mapped_column(String(255))
    isbn: Mapped[str | None] = mapped_column(String(30))
    publisher_name: Mapped[str | None] = mapped_column(String(200))
    publication_year: Mapped[int | None] = mapped_column(Integer)
    edition: Mapped[str | None] = mapped_column(String(60))
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    estimated_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    justification: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        Enum("requested", "approved", "rejected", "ordered", "received", "accessioned", name="pr_status_enum"),
        default="requested",
        nullable=False,
    )
    approved_by: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    rejection_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    po_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    request_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("purchase_requests.id", ondelete="SET NULL"))
    supplier_id: Mapped[int] = mapped_column(PKType, ForeignKey("suppliers.id"), nullable=False)
    library_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("libraries.id", ondelete="SET NULL"))
    created_by: Mapped[int] = mapped_column(PKType, ForeignKey("users.id"), nullable=False)
    approved_by: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="SET NULL"))
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    quotation_ref: Mapped[str | None] = mapped_column(String(100))
    quotation_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    budget_head: Mapped[str | None] = mapped_column(String(120), default="General Book Grant")
    status: Mapped[str] = mapped_column(
        Enum("draft", "ordered", "partially_received", "received", "accessioned", "cancelled", name="po_status_enum"),
        default="ordered",
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    items: Mapped[list["PurchaseOrderItem"]] = relationship(back_populates="po", cascade="all, delete-orphan")
    supplier = relationship("Supplier")


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    po_id: Mapped[int] = mapped_column(PKType, ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    author_names: Mapped[str | None] = mapped_column(String(255))
    isbn: Mapped[str | None] = mapped_column(String(30))
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    received_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    total_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    book_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("books.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(Enum("pending", "received", "accessioned", name="poi_status_enum"), default="pending", nullable=False)

    po: Mapped["PurchaseOrder"] = relationship(back_populates="items")


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    invoice_number: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    po_id: Mapped[int] = mapped_column(PKType, ForeignKey("purchase_orders.id"), nullable=False)
    supplier_id: Mapped[int] = mapped_column(PKType, ForeignKey("suppliers.id"), nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    payment_status: Mapped[str] = mapped_column(Enum("pending", "approved", "paid", name="inv_pay_status_enum"), default="pending", nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class Journal(Base):
    __tablename__ = "journals"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    issn: Mapped[str | None] = mapped_column(String(30))
    serial_type: Mapped[str] = mapped_column(Enum("journal", "magazine", "newspaper", name="serial_type_enum"), default="journal", nullable=False)
    publisher_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("publishers.id", ondelete="SET NULL"))
    subject_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("subjects.id", ondelete="SET NULL"))
    category_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("categories.id", ondelete="SET NULL"))
    frequency: Mapped[str] = mapped_column(
        Enum("daily", "weekly", "biweekly", "monthly", "quarterly", "biannual", "annual", name="journal_freq_enum"),
        default="monthly",
        nullable=False,
    )
    subscription_number: Mapped[str | None] = mapped_column(String(80))
    subscription_start: Mapped[date | None] = mapped_column(Date)
    subscription_end: Mapped[date | None] = mapped_column(Date)
    annual_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    language: Mapped[str | None] = mapped_column(String(60), default="English")
    rack_location: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(Enum("active", "expired", "cancelled", name="journal_status_enum"), default="active", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    issues: Mapped[list["JournalIssue"]] = relationship(back_populates="journal", cascade="all, delete-orphan")


class JournalIssue(Base):
    __tablename__ = "journal_issues"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    journal_id: Mapped[int] = mapped_column(PKType, ForeignKey("journals.id", ondelete="CASCADE"), nullable=False)
    volume: Mapped[str | None] = mapped_column(String(40))
    issue_number: Mapped[str | None] = mapped_column(String(40))
    publication_date: Mapped[date | None] = mapped_column(Date)
    received_date: Mapped[date | None] = mapped_column(Date)
    barcode: Mapped[str | None] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(Enum("expected", "received", "missing", "bound", name="ji_status_enum"), default="expected", nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    journal: Mapped["Journal"] = relationship(back_populates="issues")


class DigitalResource(Base):
    __tablename__ = "digital_resources"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(String(300))
    resource_type: Mapped[str] = mapped_column(
        Enum("ebook", "pdf", "thesis", "article", "video", "external_link", name="dr_type_enum"),
        default="ebook",
        nullable=False,
    )
    author_names: Mapped[str | None] = mapped_column(String(255))
    publisher_name: Mapped[str | None] = mapped_column(String(200))
    publication_year: Mapped[int | None] = mapped_column(Integer)
    isbn_issn: Mapped[str | None] = mapped_column(String(30))
    category_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("categories.id", ondelete="SET NULL"))
    subject_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("subjects.id", ondelete="SET NULL"))
    file_path: Mapped[str | None] = mapped_column(String(500))
    external_url: Mapped[str | None] = mapped_column(String(500))
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, default=0)
    mime_type: Mapped[str | None] = mapped_column(String(120))
    license_type: Mapped[str] = mapped_column(
        Enum("open_access", "institutional_license", "copyright_restricted", "public_domain", name="dr_license_enum"),
        default="institutional_license",
        nullable=False,
    )
    allow_download: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    access_roles: Mapped[str | None] = mapped_column(String(255), default="super_admin,library_admin,librarian,assistant_librarian,faculty,student")
    download_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    view_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("members.id", ondelete="CASCADE"))
    notification_type: Mapped[str] = mapped_column(
        Enum(
            "issue", "return", "due_reminder", "overdue", "reservation",
            "membership_expiry", "fine", "purchase_approval", "system",
            name="notif_type_enum",
        ),
        default="system",
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[str] = mapped_column(Enum("in_app", "email", "both", name="notif_chan_enum"), default="in_app", nullable=False)
    email_to: Mapped[str | None] = mapped_column(String(150))
    email_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_error: Mapped[str | None] = mapped_column(String(255))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class BarcodeRecord(Base):
    __tablename__ = "barcode_records"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    code_value: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    code_type: Mapped[str] = mapped_column(Enum("barcode", "qr", "rfid", name="bc_type_enum"), default="barcode", nullable=False)
    entity_type: Mapped[str] = mapped_column(Enum("book_copy", "member", "journal_issue", name="bc_entity_enum"), nullable=False)
    entity_id: Mapped[int] = mapped_column(PKType, nullable=False)
    image_path: Mapped[str | None] = mapped_column(String(255))
    rfid_uid: Mapped[str | None] = mapped_column(String(100))
    generated_by: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class InventoryVerification(Base):
    __tablename__ = "inventory_verifications"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    verification_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    library_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("libraries.id", ondelete="SET NULL"))
    branch_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("branches.id", ondelete="SET NULL"))
    rack_filter: Mapped[str | None] = mapped_column(String(60))
    conducted_by: Mapped[int] = mapped_column(PKType, ForeignKey("users.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    total_expected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_verified: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_missing: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_damaged: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(Enum("in_progress", "completed", "reconciled", name="iv_status_enum"), default="in_progress", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    items: Mapped[list["InventoryVerificationItem"]] = relationship(back_populates="verification", cascade="all, delete-orphan")


class InventoryVerificationItem(Base):
    __tablename__ = "inventory_verification_items"
    __table_args__ = (UniqueConstraint("verification_id", "copy_id", name="uq_ivi_ver_copy"),)

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    verification_id: Mapped[int] = mapped_column(PKType, ForeignKey("inventory_verifications.id", ondelete="CASCADE"), nullable=False)
    copy_id: Mapped[int] = mapped_column(PKType, ForeignKey("book_copies.id", ondelete="CASCADE"), nullable=False)
    expected_status: Mapped[str] = mapped_column(String(40), nullable=False)
    found_status: Mapped[str] = mapped_column(Enum("found", "missing", "damaged", "lost", "withdrawn", name="ivi_found_enum"), default="missing", nullable=False)
    scanned_barcode: Mapped[str | None] = mapped_column(String(64))
    verified_by: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    notes: Mapped[str | None] = mapped_column(String(255))

    verification: Mapped["InventoryVerification"] = relationship(back_populates="items")
    copy = relationship("BookCopy")


class BookDonation(Base):
    __tablename__ = "book_donations"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    donation_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    donor_user_id: Mapped[int] = mapped_column(PKType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("members.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    author_names: Mapped[str | None] = mapped_column(String(255))
    isbn: Mapped[str | None] = mapped_column(String(30))
    publisher_name: Mapped[str | None] = mapped_column(String(200))
    publication_year: Mapped[int | None] = mapped_column(Integer)
    book_condition: Mapped[str] = mapped_column(Enum("new", "good", "fair", name="donation_cond_enum"), default="good", nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Enum("pending", "approved", "rejected", name="donation_status_enum"), default="pending", nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    review_notes: Mapped[str | None] = mapped_column(String(255))
    created_book_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("books.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    donor = relationship("User", foreign_keys=[donor_user_id])
    member = relationship("Member")
