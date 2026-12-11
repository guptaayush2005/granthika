from datetime import date
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class MemberCreate(BaseModel):
    category_id: int
    library_id: Optional[int] = 1
    branch_id: Optional[int] = 1
    department_id: Optional[int] = None
    full_name: str = Field(..., min_length=2, max_length=150)
    enrollment_number: Optional[str] = Field(None, max_length=80)
    course: Optional[str] = Field(None, max_length=120)
    designation: Optional[str] = Field(None, max_length=120)
    email: EmailStr
    phone: Optional[str] = Field(None, max_length=30)
    address: Optional[str] = None
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    status: str = Field(default="active", pattern=r"^(active|suspended|expired|cancelled|pending)$")
    max_books_override: Optional[int] = Field(None, ge=1, le=50)
    notes: Optional[str] = None
    create_user_account: bool = False
    username: Optional[str] = None
    password: Optional[str] = None


class MemberUpdate(BaseModel):
    category_id: Optional[int] = None
    branch_id: Optional[int] = None
    department_id: Optional[int] = None
    full_name: Optional[str] = None
    enrollment_number: Optional[str] = None
    course: Optional[str] = None
    designation: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    expiry_date: Optional[date] = None
    status: Optional[str] = None
    max_books_override: Optional[int] = None
    notes: Optional[str] = None
