from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field, model_validator


class LoginRequest(BaseModel):
    username_or_email: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    username: Optional[str] = Field(None, min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    confirm_password: Optional[str] = Field(None, min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    role_code: str = Field(default="student", pattern=r"^(student|faculty|guest)$")
    department_id: Optional[int] = None
    enrollment_number: Optional[str] = Field(None, max_length=80)
    branch_name: Optional[str] = Field(None, max_length=120)
    academic_year: Optional[str] = Field(None, max_length=60)
    course: Optional[str] = Field(None, max_length=120)
    send_otp: bool = False

    @model_validator(mode="after")
    def check_passwords_and_academic_fields(self):
        if self.confirm_password is not None and self.password != self.confirm_password:
            raise ValueError("Password and confirm password do not match")
        if self.send_otp:
            if not (self.enrollment_number and self.enrollment_number.strip()):
                raise ValueError("Roll No / Enrollment No is required")
            if not ((self.branch_name and self.branch_name.strip()) or (self.course and self.course.strip())):
                raise ValueError("Branch is required")
            if not (self.academic_year and self.academic_year.strip()):
                raise ValueError("Year is required")
        return self


class CleanResetRequest(BaseModel):
    confirm: str = Field(..., min_length=1)


class OtpVerifyRequest(BaseModel):
    email: EmailStr
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: str = Field(default="register", pattern=r"^(register|reset_password|login)$")


class OtpResendRequest(BaseModel):
    email: EmailStr
    purpose: str = Field(default="register", pattern=r"^(register|reset_password|login)$")


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: Optional[str] = Field(None, min_length=10, max_length=255)
    email: Optional[EmailStr] = None
    otp: Optional[str] = Field(None, min_length=6, max_length=6, pattern=r"^\d{6}$")
    new_password: str = Field(..., min_length=6, max_length=128)
    confirm_password: Optional[str] = Field(None, min_length=6, max_length=128)

    @model_validator(mode="after")
    def validate_reset_payload(self):
        if not self.token and not (self.email and self.otp):
            raise ValueError("Provide either a reset token or email + 6-digit OTP")
        if self.confirm_password is not None and self.new_password != self.confirm_password:
            raise ValueError("New password and confirm password do not match")
        return self


class GoogleExchangeRequest(BaseModel):
    code: str = Field(..., min_length=10, max_length=1000)


class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = Field(None, min_length=10, max_length=2000)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    current_password: Optional[str] = Field(None, max_length=128)
    new_password: Optional[str] = Field(None, min_length=6, max_length=128)


class AdminCreateUserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=150)
    phone: Optional[str] = None
    role_code: str = Field(..., min_length=2, max_length=50)
    branch_id: Optional[int] = None
    department_id: Optional[int] = None
    is_approved: bool = True
    is_active: bool = True


class AdminActivateUserRequest(BaseModel):
    mode: str = Field(default="permanent", pattern=r"^(permanent|hours|days)$")
    duration_value: Optional[int] = Field(None, ge=1, le=3650)

    @model_validator(mode="after")
    def validate_duration(self):
        if self.mode in ("hours", "days") and not self.duration_value:
            raise ValueError("Please enter a timeline duration for temporary activation")
        return self


class UserSummary(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    role_code: str
    role_name: str
    is_active: bool
    is_approved: bool
    is_verified: bool = True
    auth_provider: str = "local"
    is_permanent_active: bool = True
    access_expires_at: Optional[datetime] = None
    member_id: Optional[int] = None
    member_code: Optional[str] = None
    permissions: List[str] = []
    last_login_at: Optional[datetime] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    csrf_token: Optional[str] = None
    session_id: Optional[str] = None
    user: UserSummary
