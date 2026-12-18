from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, model_validator


class PersonalProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    roll_number: Optional[str] = Field(None, max_length=80)
    branch_name: Optional[str] = Field(None, max_length=120)
    academic_year: Optional[str] = Field(None, max_length=60)
    bio: Optional[str] = Field(None, max_length=1000)
    preferred_language: Optional[str] = Field(None, min_length=2, max_length=40)
    interests: Optional[str] = Field(None, max_length=255)
    reading_goal_books: Optional[int] = Field(None, ge=1, le=500)
    email_notifications: Optional[bool] = None
    show_reading_activity: Optional[bool] = None


class SaveBookRequest(BaseModel):
    book_id: Optional[int] = None
    digital_resource_id: Optional[int] = None
    notes: Optional[str] = Field(None, max_length=500)

    @model_validator(mode="after")
    def require_one_target(self):
        if not self.book_id and not self.digital_resource_id:
            raise ValueError("Specify either book_id or digital_resource_id to save")
        return self


class SavedBookOut(BaseModel):
    id: int
    user_id: int
    book_id: Optional[int] = None
    digital_resource_id: Optional[int] = None
    title: str
    author_names: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime


class ReadingHistoryRequest(BaseModel):
    book_id: Optional[int] = None
    digital_resource_id: Optional[int] = None
    title: Optional[str] = Field(None, max_length=300)
    author_names: Optional[str] = Field(None, max_length=255)
    progress_percent: int = Field(default=10, ge=0, le=100)
    status: str = Field(default="reading", pattern=r"^(reading|completed|borrowed)$")
    notes: Optional[str] = Field(None, max_length=500)

    @model_validator(mode="after")
    def validate_source_or_title(self):
        if not self.book_id and not self.digital_resource_id and not (self.title and self.title.strip()):
            raise ValueError("Provide book_id, digital_resource_id, or a title")
        return self


class ReadingHistoryOut(BaseModel):
    id: int
    user_id: int
    book_id: Optional[int] = None
    digital_resource_id: Optional[int] = None
    title: str
    author_names: Optional[str] = None
    progress_percent: int
    status: str
    notes: Optional[str] = None
    last_read_at: datetime
