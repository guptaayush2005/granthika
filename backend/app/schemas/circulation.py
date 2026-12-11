from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field


class IssueBookRequest(BaseModel):
    member_identifier: str = Field(..., description="Member code, barcode, or numeric member ID")
    copy_identifier: str = Field(..., description="Book copy barcode, accession number, or numeric copy ID")
    loan_days_override: Optional[int] = Field(None, ge=1, le=180)
    remarks: Optional[str] = Field(None, max_length=255)


class ReturnBookRequest(BaseModel):
    issue_or_copy_identifier: str = Field(..., description="Issue number, copy barcode, accession number, or issue ID")
    condition_on_return: str = Field(default="good", pattern=r"^(good|damaged|lost)$")
    damage_charge: Optional[Decimal] = Field(default=Decimal("0.00"), ge=0)
    notes: Optional[str] = Field(None, max_length=255)


class RenewBookRequest(BaseModel):
    issue_id: int
    extra_days: Optional[int] = Field(None, ge=1, le=90)
    notes: Optional[str] = None


class ReservationCreateRequest(BaseModel):
    book_id: int
    member_id: Optional[int] = None
    notes: Optional[str] = None


class FinePaymentRequest(BaseModel):
    amount: Decimal = Field(..., gt=0)
    payment_method: str = Field(default="cash", pattern=r"^(cash|card|upi|online|bank_transfer)$")
    transaction_ref: Optional[str] = None
    notes: Optional[str] = None


class FineWaiveRequest(BaseModel):
    waive_amount: Optional[Decimal] = Field(None, gt=0)
    waiver_reason: str = Field(..., min_length=3, max_length=255)
