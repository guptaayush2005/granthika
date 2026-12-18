from datetime import date, datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.catalog import Author, Book, BookAuthor, BookCopy, Publisher
from app.models.core import User
from app.models.membership import Member
from app.models.operations import BookDonation
from app.services.audit_service import log_audit
from app.services.barcode_service import generate_barcode_image, register_barcode_record
from app.services.notification_service import create_notification
from app.utils.deps import STAFF_ROLES, get_current_user, require_roles
from app.utils.security import generate_code

router = APIRouter(prefix="/api/donations", tags=["Book Donations"])


class BookDonationCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=300)
    author_names: Optional[str] = Field(None, max_length=255)
    isbn: Optional[str] = Field(None, max_length=30)
    publisher_name: Optional[str] = Field(None, max_length=200)
    publication_year: Optional[int] = Field(None, ge=1400, le=2100)
    book_condition: str = Field(default="good", pattern=r"^(new|good|fair)$")
    quantity: int = Field(default=1, ge=1, le=50)
    notes: Optional[str] = None


class BookDonationDecision(BaseModel):
    approve: bool = True
    is_reference_only: bool = False
    rack_number: Optional[str] = "R-DON-01"
    shelf_number: Optional[str] = "S-01"
    review_notes: Optional[str] = None


def _serialize_donation(d: BookDonation) -> dict:
    return {
        "id": d.id,
        "donation_number": d.donation_number,
        "donor_user_id": d.donor_user_id,
        "donor_name": d.donor.full_name if d.donor else None,
        "donor_email": d.donor.email if d.donor else None,
        "member_id": d.member_id,
        "member_code": d.member.member_code if d.member else None,
        "title": d.title,
        "author_names": d.author_names,
        "isbn": d.isbn,
        "publisher_name": d.publisher_name,
        "publication_year": d.publication_year,
        "book_condition": d.book_condition,
        "quantity": d.quantity,
        "notes": d.notes,
        "status": d.status,
        "reviewed_at": d.reviewed_at,
        "review_notes": d.review_notes,
        "created_book_id": d.created_book_id,
        "created_at": d.created_at,
    }


@router.get("")
def list_donations(current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(BookDonation).options(joinedload(BookDonation.donor), joinedload(BookDonation.member))
    if current.role.code not in STAFF_ROLES:
        q = q.filter(BookDonation.donor_user_id == current.id)
    rows = q.order_by(BookDonation.created_at.desc()).all()
    return [_serialize_donation(r) for r in rows]


@router.post("", status_code=201)
def submit_donation(
    payload: BookDonationCreate,
    request: Request,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    member = db.query(Member).filter(Member.user_id == current.id).first()
    donation = BookDonation(
        donation_number=generate_code("DON"),
        donor_user_id=current.id,
        member_id=member.id if member else None,
        title=payload.title.strip(),
        author_names=payload.author_names.strip() if payload.author_names else None,
        isbn=payload.isbn.strip() if payload.isbn else None,
        publisher_name=payload.publisher_name.strip() if payload.publisher_name else None,
        publication_year=payload.publication_year,
        book_condition=payload.book_condition,
        quantity=payload.quantity,
        notes=payload.notes,
        status="pending",
    )
    db.add(donation)
    log_audit(db, action="BOOK_DONATION_SUBMITTED", module="donations", user=current, entity_type="book_donation", entity_id=donation.donation_number, request=request)
    db.commit()
    db.refresh(donation)
    return _serialize_donation(donation)


@router.post("/{donation_id}/decision")
def decide_donation(
    donation_id: int,
    payload: BookDonationDecision,
    request: Request,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    don = db.query(BookDonation).options(joinedload(BookDonation.donor)).filter(BookDonation.id == donation_id).first()
    if not don:
        raise HTTPException(status_code=404, detail="Book donation record not found")
    if don.status != "pending":
        raise HTTPException(status_code=400, detail=f"Donation is already '{don.status}'")

    don.reviewed_by = staff.id
    don.reviewed_at = datetime.now()
    don.review_notes = payload.review_notes

    if not payload.approve:
        don.status = "rejected"
        if don.donor:
            create_notification(
                db,
                notification_type="system",
                title=f"Book Donation Update: {don.title}",
                message=f"Your donation offer ({don.donation_number}) could not be accepted. Reason: {payload.review_notes or 'Not specified'}.",
                user_id=don.donor_user_id,
                member_id=don.member_id,
                email_to=don.donor.email,
            )
        log_audit(db, action="BOOK_DONATION_REJECTED", module="donations", user=staff, entity_type="book_donation", entity_id=don.donation_number, request=request)
        db.commit()
        return {"id": don.id, "donation_number": don.donation_number, "status": don.status}

    # Approve and automatically catalogue/accession donated copies
    book = None
    if don.isbn:
        book = db.query(Book).filter(Book.isbn13 == don.isbn).first()
    if not book:
        pub_id = None
        if don.publisher_name:
            pub = db.query(Publisher).filter(Publisher.name == don.publisher_name).first()
            if not pub:
                pub = Publisher(name=don.publisher_name)
                db.add(pub)
                db.flush()
            pub_id = pub.id
        book = Book(
            isbn13=don.isbn,
            title=don.title,
            publication_year=don.publication_year,
            publisher_id=pub_id,
            call_number=f"DON {don.title[:3].upper()}",
            material_type="reference" if payload.is_reference_only else "book",
            is_reference_only=payload.is_reference_only,
            library_id=1,
            created_by=staff.id,
        )
        db.add(book)
        db.flush()
        if don.author_names:
            for idx, name in enumerate(don.author_names.replace(";", ",").split(","), start=1):
                clean = name.strip()
                if not clean:
                    continue
                auth = db.query(Author).filter(Author.name == clean).first()
                if not auth:
                    auth = Author(name=clean)
                    db.add(auth)
                    db.flush()
                db.add(BookAuthor(book_id=book.id, author_id=auth.id, role="author", author_order=idx))

    cond = "good" if don.book_condition in ("new", "good") else "fair"
    created_accessions = []
    for i in range(don.quantity):
        acc = generate_code("ACC") + f"-D{don.id}{i+1}"
        bc = generate_code("BK").replace("-", "") + f"{i+1}"
        cp = BookCopy(
            book_id=book.id,
            accession_number=acc[:60],
            barcode=bc[:64],
            branch_id=1,
            rack_number=payload.rack_number or "R-DON-01",
            shelf_number=payload.shelf_number or "S-01",
            condition_status=cond,
            availability_status="available",
            acquisition_source=f"Student Donation ({don.donation_number})",
            acquired_date=date.today(),
        )
        db.add(cp)
        db.flush()
        img = generate_barcode_image(cp.barcode)
        register_barcode_record(db, cp.barcode, "barcode", "book_copy", cp.id, img, generated_by=staff.id)
        created_accessions.append(cp.accession_number)

    book.total_copies = db.query(BookCopy).filter(BookCopy.book_id == book.id, BookCopy.availability_status != "withdrawn").count()
    book.available_copies = db.query(BookCopy).filter(BookCopy.book_id == book.id, BookCopy.availability_status == "available").count()
    don.status = "approved"
    don.created_book_id = book.id

    if don.donor:
        create_notification(
            db,
            notification_type="system",
            title=f"Thank You! Book Donation Accepted: {don.title}",
            message=f"Your donated book(s) ({don.donation_number}) have been accessioned into GRANTHIKA Library ({', '.join(created_accessions)}).",
            user_id=don.donor_user_id,
            member_id=don.member_id,
            email_to=don.donor.email,
        )

    log_audit(db, action="BOOK_DONATION_APPROVED", module="donations", user=staff, entity_type="book_donation", entity_id=don.donation_number, details={"copies": created_accessions}, request=request)
    db.commit()
    return {
        "id": don.id,
        "donation_number": don.donation_number,
        "status": don.status,
        "book_id": book.id,
        "accessioned_copies": created_accessions,
    }
