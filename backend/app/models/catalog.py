from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.models.core import PKType


class Author(Base):
    __tablename__ = "authors"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort_name: Mapped[str | None] = mapped_column(String(200))
    orcid: Mapped[str | None] = mapped_column(String(50))
    nationality: Mapped[str | None] = mapped_column(String(80))
    birth_year: Mapped[int | None] = mapped_column(Integer)
    bio: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class Publisher(Base):
    __tablename__ = "publishers"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    code: Mapped[str | None] = mapped_column(String(40))
    city: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(100))
    website: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    parent_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("categories.id", ondelete="SET NULL"))
    description: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    code: Mapped[str | None] = mapped_column(String(50))
    authority_source: Mapped[str | None] = mapped_column(String(80), default="LCSH")
    description: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class Classification(Base):
    __tablename__ = "classifications"
    __table_args__ = (UniqueConstraint("scheme", "code", name="uq_class_scheme_code"),)

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    scheme: Mapped[str] = mapped_column(Enum("DDC", "UDC", "LC", name="class_scheme"), default="DDC", nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255))
    parent_code: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class Book(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    isbn13: Mapped[str | None] = mapped_column(String(20))
    isbn10: Mapped[str | None] = mapped_column(String(20))
    issn: Mapped[str | None] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(String(300))
    edition: Mapped[str | None] = mapped_column(String(80))
    publication_year: Mapped[int | None] = mapped_column(Integer)
    language: Mapped[str] = mapped_column(String(60), default="English", nullable=False)
    pages: Mapped[int | None] = mapped_column(Integer)
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    publisher_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("publishers.id", ondelete="SET NULL"))
    category_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("categories.id", ondelete="SET NULL"))
    subject_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("subjects.id", ondelete="SET NULL"))
    classification_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("classifications.id", ondelete="SET NULL"))
    ddc_number: Mapped[str | None] = mapped_column(String(50))
    udc_number: Mapped[str | None] = mapped_column(String(50))
    call_number: Mapped[str | None] = mapped_column(String(80))
    cover_image_url: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    marc21_json: Mapped[dict | None] = mapped_column(JSON)
    dublin_core_json: Mapped[dict | None] = mapped_column(JSON)
    material_type: Mapped[str] = mapped_column(
        Enum("book", "reference", "thesis", "ebook", "audiovisual", name="material_type_enum"),
        default="book",
        nullable=False,
    )
    is_popular: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_reference_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    library_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("libraries.id", ondelete="SET NULL"))
    total_copies: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    available_copies: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[int | None] = mapped_column(PKType, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    publisher: Mapped["Publisher | None"] = relationship()
    category: Mapped["Category | None"] = relationship()
    subject: Mapped["Subject | None"] = relationship()
    classification: Mapped["Classification | None"] = relationship()
    book_authors: Mapped[list["BookAuthor"]] = relationship(back_populates="book", cascade="all, delete-orphan")
    copies: Mapped[list["BookCopy"]] = relationship(back_populates="book", cascade="all, delete-orphan")


class BookAuthor(Base):
    __tablename__ = "book_authors"
    __table_args__ = (UniqueConstraint("book_id", "author_id", "role", name="uq_book_author_role"),)

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    book_id: Mapped[int] = mapped_column(PKType, ForeignKey("books.id", ondelete="CASCADE"), nullable=False)
    author_id: Mapped[int] = mapped_column(PKType, ForeignKey("authors.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(Enum("author", "co_author", "editor", "translator", name="author_role_enum"), default="author", nullable=False)
    author_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    book: Mapped["Book"] = relationship(back_populates="book_authors")
    author: Mapped["Author"] = relationship()


class BookCopy(Base):
    __tablename__ = "book_copies"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    book_id: Mapped[int] = mapped_column(PKType, ForeignKey("books.id", ondelete="CASCADE"), nullable=False)
    accession_number: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    barcode: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    rfid_tag: Mapped[str | None] = mapped_column(String(80), unique=True)
    branch_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("branches.id", ondelete="SET NULL"))
    rack_number: Mapped[str | None] = mapped_column(String(40))
    shelf_number: Mapped[str | None] = mapped_column(String(40))
    condition_status: Mapped[str] = mapped_column(
        Enum("good", "fair", "damaged", "lost", "withdrawn", "under_repair", name="copy_condition_enum"),
        default="good",
        nullable=False,
    )
    availability_status: Mapped[str] = mapped_column(
        Enum("available", "issued", "reserved", "lost", "damaged", "withdrawn", name="copy_avail_enum"),
        default="available",
        nullable=False,
    )
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), default=Decimal("0.00"))
    acquisition_source: Mapped[str | None] = mapped_column(String(120), default="Purchase")
    invoice_id: Mapped[int | None] = mapped_column(PKType, ForeignKey("invoices.id", ondelete="SET NULL"))
    acquired_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    book: Mapped["Book"] = relationship(back_populates="copies")
    branch = relationship("Branch")
