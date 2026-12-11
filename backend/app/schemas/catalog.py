from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class BookCopyCreate(BaseModel):
    accession_number: Optional[str] = Field(None, max_length=60)
    barcode: Optional[str] = Field(None, max_length=64)
    rfid_tag: Optional[str] = Field(None, max_length=80)
    branch_id: Optional[int] = 1
    rack_number: Optional[str] = Field(None, max_length=40)
    shelf_number: Optional[str] = Field(None, max_length=40)
    condition_status: str = Field(default="good", pattern=r"^(good|fair|damaged|lost|withdrawn|under_repair)$")
    availability_status: str = Field(default="available", pattern=r"^(available|issued|reserved|lost|damaged|withdrawn)$")
    purchase_price: Optional[Decimal] = Decimal("0.00")
    acquisition_source: Optional[str] = "Purchase"
    acquired_date: Optional[date] = None
    notes: Optional[str] = None


class BookCopyUpdate(BaseModel):
    rack_number: Optional[str] = None
    shelf_number: Optional[str] = None
    rfid_tag: Optional[str] = None
    condition_status: Optional[str] = None
    availability_status: Optional[str] = None
    branch_id: Optional[int] = None
    notes: Optional[str] = None


class BookCreate(BaseModel):
    isbn13: Optional[str] = Field(None, max_length=20)
    isbn10: Optional[str] = Field(None, max_length=20)
    issn: Optional[str] = Field(None, max_length=20)
    title: str = Field(..., min_length=1, max_length=300)
    subtitle: Optional[str] = Field(None, max_length=300)
    edition: Optional[str] = Field(None, max_length=80)
    publication_year: Optional[int] = Field(None, ge=1400, le=2100)
    language: str = Field(default="English", max_length=60)
    pages: Optional[int] = Field(None, ge=1)
    price: Optional[Decimal] = Decimal("0.00")
    publisher_name: Optional[str] = None
    publisher_id: Optional[int] = None
    category_id: Optional[int] = None
    subject_id: Optional[int] = None
    classification_id: Optional[int] = None
    ddc_number: Optional[str] = None
    udc_number: Optional[str] = None
    call_number: Optional[str] = None
    cover_image_url: Optional[str] = None
    description: Optional[str] = None
    author_names: List[str] = Field(default_factory=list)
    co_author_names: List[str] = Field(default_factory=list)
    material_type: str = Field(default="book", pattern=r"^(book|reference|thesis|ebook|audiovisual)$")
    is_popular: bool = False
    is_reference_only: bool = False
    marc21_json: Optional[Dict[str, Any]] = None
    dublin_core_json: Optional[Dict[str, Any]] = None
    initial_copies: int = Field(default=1, ge=0, le=50)
    rack_number: Optional[str] = "R-GEN-01"
    shelf_number: Optional[str] = "S-01"
    branch_id: Optional[int] = 1


class BookUpdate(BaseModel):
    isbn13: Optional[str] = None
    isbn10: Optional[str] = None
    issn: Optional[str] = None
    title: Optional[str] = None
    subtitle: Optional[str] = None
    edition: Optional[str] = None
    publication_year: Optional[int] = None
    language: Optional[str] = None
    pages: Optional[int] = None
    price: Optional[Decimal] = None
    publisher_name: Optional[str] = None
    category_id: Optional[int] = None
    subject_id: Optional[int] = None
    ddc_number: Optional[str] = None
    udc_number: Optional[str] = None
    call_number: Optional[str] = None
    cover_image_url: Optional[str] = None
    description: Optional[str] = None
    author_names: Optional[List[str]] = None
    material_type: Optional[str] = None
    is_popular: Optional[bool] = None
    is_reference_only: Optional[bool] = None
    marc21_json: Optional[Dict[str, Any]] = None
    dublin_core_json: Optional[Dict[str, Any]] = None
