from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import (
    Book,
    BookAuthor,
    BookCopy,
    BookIssue,
    DigitalResource,
    Fine,
    Member,
    ReadingHistory,
    Reservation,
    Role,
    SavedBook,
    User,
    UserProfile,
)
from app.schemas.personal import (
    PersonalProfileUpdate,
    ReadingHistoryOut,
    ReadingHistoryRequest,
    SaveBookRequest,
    SavedBookOut,
)
from app.services.audit_service import log_audit
from app.utils.deps import get_current_user

router = APIRouter(prefix="/api/personal", tags=["Personal Library"])


def _get_or_create_profile(db: Session, user: User) -> UserProfile:
    prof = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if not prof:
        prof = UserProfile(user_id=user.id, preferred_language="English", reading_goal_books=12)
        db.add(prof)
        db.commit()
        db.refresh(prof)
    return prof


def _book_authors_str(book: Book) -> str:
    names = [ba.author.name for ba in (book.book_authors or []) if ba.author]
    return ", ".join(names)


@router.get("/profile")
def get_my_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_or_create_profile(db, current_user)
    role = db.get(Role, current_user.role_id)
    member = db.query(Member).filter(Member.user_id == current_user.id).first()
    return {
        "user_id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "phone": current_user.phone,
        "avatar_url": current_user.avatar_url,
        "role_code": role.code if role else "guest",
        "role_name": role.name if role else "Guest",
        "auth_provider": getattr(current_user, "auth_provider", "local"),
        "is_verified": current_user.is_verified,
        "member_code": member.member_code if member else None,
        "roll_number": prof.roll_number or (member.enrollment_number if member else None),
        "branch_name": prof.branch_name or (member.course if member else None),
        "academic_year": prof.academic_year or (member.designation if member else None),
        "bio": prof.bio,
        "preferred_language": prof.preferred_language,
        "interests": prof.interests,
        "reading_goal_books": prof.reading_goal_books,
        "email_notifications": prof.email_notifications,
        "show_reading_activity": prof.show_reading_activity,
        "updated_at": prof.updated_at,
    }


@router.put("/profile")
def update_my_profile(
    payload: PersonalProfileUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prof = _get_or_create_profile(db, current_user)
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
        member = db.query(Member).filter(Member.user_id == current_user.id).first()
        if member:
            member.full_name = current_user.full_name
    if payload.phone is not None:
        current_user.phone = payload.phone.strip() or None
        member = db.query(Member).filter(Member.user_id == current_user.id).first()
        if member:
            member.phone = current_user.phone
    if payload.roll_number is not None:
        prof.roll_number = payload.roll_number.strip() or None
        member = db.query(Member).filter(Member.user_id == current_user.id).first()
        if member:
            member.enrollment_number = prof.roll_number
    if payload.branch_name is not None:
        prof.branch_name = payload.branch_name.strip() or None
        member = db.query(Member).filter(Member.user_id == current_user.id).first()
        if member:
            member.course = prof.branch_name
    if payload.academic_year is not None:
        prof.academic_year = payload.academic_year.strip() or None
        member = db.query(Member).filter(Member.user_id == current_user.id).first()
        if member:
            member.designation = prof.academic_year
    if payload.bio is not None:
        prof.bio = payload.bio.strip() or None
    if payload.preferred_language is not None:
        prof.preferred_language = payload.preferred_language.strip()
    if payload.interests is not None:
        prof.interests = payload.interests.strip() or None
    if payload.reading_goal_books is not None:
        prof.reading_goal_books = payload.reading_goal_books
    if payload.email_notifications is not None:
        prof.email_notifications = payload.email_notifications
    if payload.show_reading_activity is not None:
        prof.show_reading_activity = payload.show_reading_activity

    log_audit(db, user=current_user, action="personal.profile_update", module="personal_library", request=request)
    db.commit()
    return get_my_profile(current_user=current_user, db=db)


@router.get("/dashboard")
def get_personal_dashboard(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = _get_or_create_profile(db, current_user)
    member = db.query(Member).filter(Member.user_id == current_user.id).first()

    borrowed_items = []
    pending_fines = 0.0
    reservations_count = 0
    if member:
        issues = (
            db.query(BookIssue)
            .options(joinedload(BookIssue.copy), joinedload(BookIssue.book))
            .filter(BookIssue.member_id == member.id)
            .order_by(BookIssue.issue_date.desc())
            .all()
        )
        for iss in issues:
            borrowed_items.append(
                {
                    "issue_id": iss.id,
                    "issue_number": iss.issue_number,
                    "book_id": iss.book_id,
                    "book_title": iss.book.title if iss.book else "Library Volume",
                    "issue_date": iss.issue_date,
                    "due_date": iss.due_date,
                    "return_date": iss.return_date,
                    "status": iss.status,
                }
            )
        fines = db.query(Fine).filter(Fine.member_id == member.id).all()
        pending_fines = sum(float(f.balance_amount or 0) for f in fines)
        reservations_count = (
            db.query(Reservation)
            .filter(Reservation.member_id == member.id, Reservation.status.in_(["waiting", "ready"]))
            .count()
        )

    saved_count = db.query(SavedBook).filter(SavedBook.user_id == current_user.id).count()
    history_items = (
        db.query(ReadingHistory)
        .filter(ReadingHistory.user_id == current_user.id)
        .order_by(ReadingHistory.last_read_at.desc())
        .limit(10)
        .all()
    )

    return {
        "user": {
            "id": current_user.id,
            "full_name": current_user.full_name,
            "email": current_user.email,
            "auth_provider": getattr(current_user, "auth_provider", "local"),
            "is_verified": current_user.is_verified,
            "member_code": member.member_code if member else None,
        },
        "profile": {
            "preferred_language": prof.preferred_language,
            "reading_goal_books": prof.reading_goal_books,
            "email_notifications": prof.email_notifications,
        },
        "stats": {
            "active_loans": sum(1 for x in borrowed_items if x["status"] in {"issued", "overdue"}),
            "completed_loans": sum(1 for x in borrowed_items if x["status"] == "returned"),
            "saved_books": saved_count,
            "reading_history_count": db.query(ReadingHistory).filter(ReadingHistory.user_id == current_user.id).count(),
            "reservations": reservations_count,
            "pending_fines": round(pending_fines, 2),
        },
        "recent_loans": borrowed_items[:6],
        "recent_history": [
            {
                "id": h.id,
                "title": h.title,
                "author_names": h.author_names,
                "progress_percent": h.progress_percent,
                "status": h.status,
                "last_read_at": h.last_read_at,
            }
            for h in history_items
        ],
    }


@router.get("/my-books")
def get_my_books(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    member = db.query(Member).filter(Member.user_id == current_user.id).first()
    borrowed = []
    if member:
        issues = (
            db.query(BookIssue)
            .options(joinedload(BookIssue.copy), joinedload(BookIssue.book))
            .filter(BookIssue.member_id == member.id)
            .order_by(BookIssue.issue_date.desc())
            .all()
        )
        for iss in issues:
            borrowed.append(
                {
                    "issue_id": iss.id,
                    "issue_number": iss.issue_number,
                    "book_id": iss.book_id,
                    "book_title": iss.book.title if iss.book else "Volume",
                    "accession_number": iss.copy.accession_number if iss.copy else "-",
                    "issue_date": iss.issue_date,
                    "due_date": iss.due_date,
                    "status": iss.status,
                }
            )

    saved = (
        db.query(SavedBook)
        .filter(SavedBook.user_id == current_user.id)
        .order_by(SavedBook.created_at.desc())
        .all()
    )
    return {
        "borrowed": borrowed,
        "saved": [SavedBookOut.model_validate(s, from_attributes=True) for s in saved],
    }


@router.get("/saved-books", response_model=List[SavedBookOut])
def list_saved_books(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(SavedBook)
        .filter(SavedBook.user_id == current_user.id)
        .order_by(SavedBook.created_at.desc())
        .all()
    )
    return [SavedBookOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/saved-books", response_model=SavedBookOut, status_code=status.HTTP_201_CREATED)
def save_book(
    payload: SaveBookRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    title = ""
    authors = None
    if payload.book_id:
        book = (
            db.query(Book)
            .options(joinedload(Book.book_authors).joinedload(BookAuthor.author))
            .filter(Book.id == payload.book_id)
            .first()
        )
        if not book:
            raise HTTPException(status_code=404, detail="Book not found")
        existing = (
            db.query(SavedBook)
            .filter(SavedBook.user_id == current_user.id, SavedBook.book_id == payload.book_id)
            .first()
        )
        if existing:
            return SavedBookOut.model_validate(existing, from_attributes=True)
        title = book.title
        authors = _book_authors_str(book) or None
    elif payload.digital_resource_id:
        dr = db.get(DigitalResource, payload.digital_resource_id)
        if not dr or not dr.is_active:
            raise HTTPException(status_code=404, detail="Digital resource not found")
        existing = (
            db.query(SavedBook)
            .filter(
                SavedBook.user_id == current_user.id,
                SavedBook.digital_resource_id == payload.digital_resource_id,
            )
            .first()
        )
        if existing:
            return SavedBookOut.model_validate(existing, from_attributes=True)
        title = dr.title
        authors = dr.author_names

    row = SavedBook(
        user_id=current_user.id,
        book_id=payload.book_id,
        digital_resource_id=payload.digital_resource_id,
        title=title,
        author_names=authors,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return SavedBookOut.model_validate(row, from_attributes=True)


@router.delete("/saved-books/{saved_id}")
def remove_saved_book(
    saved_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(SavedBook, saved_id)
    if not row:
        raise HTTPException(status_code=404, detail="Saved book entry not found")
    if row.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You cannot access or modify another user's saved books")
    db.delete(row)
    db.commit()
    return {"message": "Removed from Saved Books"}


@router.get("/reading-history", response_model=List[ReadingHistoryOut])
def list_reading_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(ReadingHistory)
        .filter(ReadingHistory.user_id == current_user.id)
        .order_by(ReadingHistory.last_read_at.desc())
        .all()
    )
    return [ReadingHistoryOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/reading-history", response_model=ReadingHistoryOut, status_code=status.HTTP_201_CREATED)
def upsert_reading_history(
    payload: ReadingHistoryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    title = (payload.title or "").strip()
    authors = (payload.author_names or "").strip() or None

    existing: Optional[ReadingHistory] = None
    if payload.book_id:
        book = (
            db.query(Book)
            .options(joinedload(Book.book_authors).joinedload(BookAuthor.author))
            .filter(Book.id == payload.book_id)
            .first()
        )
        if not book:
            raise HTTPException(status_code=404, detail="Book not found")
        title = title or book.title
        authors = authors or _book_authors_str(book) or None
        existing = (
            db.query(ReadingHistory)
            .filter(ReadingHistory.user_id == current_user.id, ReadingHistory.book_id == payload.book_id)
            .first()
        )
    elif payload.digital_resource_id:
        dr = db.get(DigitalResource, payload.digital_resource_id)
        if not dr or not dr.is_active:
            raise HTTPException(status_code=404, detail="Digital resource not found")
        title = title or dr.title
        authors = authors or dr.author_names
        existing = (
            db.query(ReadingHistory)
            .filter(
                ReadingHistory.user_id == current_user.id,
                ReadingHistory.digital_resource_id == payload.digital_resource_id,
            )
            .first()
        )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if existing:
        existing.progress_percent = payload.progress_percent
        existing.status = "completed" if payload.progress_percent >= 100 else payload.status
        if payload.notes is not None:
            existing.notes = payload.notes.strip() or None
        existing.last_read_at = now
        db.commit()
        db.refresh(existing)
        return ReadingHistoryOut.model_validate(existing, from_attributes=True)

    row = ReadingHistory(
        user_id=current_user.id,
        book_id=payload.book_id,
        digital_resource_id=payload.digital_resource_id,
        title=title,
        author_names=authors,
        progress_percent=payload.progress_percent,
        status="completed" if payload.progress_percent >= 100 else payload.status,
        notes=payload.notes.strip() if payload.notes else None,
        last_read_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return ReadingHistoryOut.model_validate(row, from_attributes=True)


@router.delete("/reading-history/{history_id}")
def delete_reading_history(
    history_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(ReadingHistory, history_id)
    if not row:
        raise HTTPException(status_code=404, detail="Reading history entry not found")
    if row.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You cannot access or modify another user's reading history")
    db.delete(row)
    db.commit()
    return {"message": "Reading history entry deleted"}
