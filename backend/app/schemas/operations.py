from datetime import date
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field


class SupplierCreate(BaseModel):
    code: Optional[str] = None
    name: str = Field(..., min_length=2, max_length=200)
    contact_person: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    gst_number: Optional[str] = None
    bank_details: Optional[str] = None
    rating: Optional[Decimal] = Decimal("5.00")


class PurchaseRequestCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=300)
    author_names: Optional[str] = None
    isbn: Optional[str] = None
    publisher_name: Optional[str] = None
    publication_year: Optional[int] = None
    edition: Optional[str] = None
    quantity: int = Field(default=1, ge=1, le=500)
    estimated_price: Optional[Decimal] = Decimal("0.00")
    department_id: Optional[int] = None
    justification: Optional[str] = None


class PurchaseApprovalRequest(BaseModel):
    approve: bool = True
    rejection_reason: Optional[str] = None


class POItemInput(BaseModel):
    title: str
    author_names: Optional[str] = None
    isbn: Optional[str] = None
    quantity: int = Field(default=1, ge=1)
    unit_price: Decimal = Field(default=Decimal("0.00"), ge=0)


class PurchaseOrderCreate(BaseModel):
    request_id: Optional[int] = None
    supplier_id: int
    expected_delivery_date: Optional[date] = None
    quotation_ref: Optional[str] = None
    quotation_amount: Optional[Decimal] = Decimal("0.00")
    budget_head: Optional[str] = "General Book Grant"
    notes: Optional[str] = None
    items: List[POItemInput] = Field(..., min_length=1)


class InvoiceCreate(BaseModel):
    invoice_number: str
    po_id: int
    invoice_date: date
    due_date: Optional[date] = None
    subtotal: Decimal = Field(..., ge=0)
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: Optional[str] = None


class JournalCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    issn: Optional[str] = None
    serial_type: str = Field(default="journal", pattern=r"^(journal|magazine|newspaper)$")
    publisher_id: Optional[int] = None
    subject_id: Optional[int] = None
    category_id: Optional[int] = None
    frequency: str = Field(default="monthly", pattern=r"^(daily|weekly|biweekly|monthly|quarterly|biannual|annual)$")
    subscription_number: Optional[str] = None
    subscription_start: Optional[date] = None
    subscription_end: Optional[date] = None
    annual_cost: Optional[Decimal] = Decimal("0.00")
    language: Optional[str] = "English"
    rack_location: Optional[str] = None
    notes: Optional[str] = None


class JournalIssueCreate(BaseModel):
    volume: Optional[str] = None
    issue_number: str
    publication_date: Optional[date] = None
    received_date: Optional[date] = None
    status: str = Field(default="expected", pattern=r"^(expected|received|missing|bound)$")
    notes: Optional[str] = None


class InventoryVerificationCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    branch_id: Optional[int] = None
    rack_filter: Optional[str] = None
    notes: Optional[str] = None


class InventoryScanRequest(BaseModel):
    barcode_or_accession: str
    found_status: str = Field(default="found", pattern=r"^(found|missing|damaged|lost|withdrawn)$")
    notes: Optional[str] = None


class SettingUpdateRequest(BaseModel):
    setting_value: str
    description: Optional[str] = None
