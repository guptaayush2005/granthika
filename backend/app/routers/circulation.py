from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.catalog import Book, BookCopy
from app.models.circulation import BookIssue, BookReturn, Fine, Renewal, Reservation
from app.models.core import LibrarySetting, User
from app.models.membership import Member
from app.schemas.circulation import (
    IssueBookRequest,
    RenewBookRequest,
    ReservationCreateRequest,
    ReturnBookRequest,
)
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.services.pdf_service import build_receipt_pdf
from app.utils.deps import STAFF_ROLES, get_current_user, require_roles
from app.utils.security import generate_code

router = APIRouter(prefix="/api/circulation", tags=["Circulation Management"])


def _resolve_member(identifier: str, db: Session) -> Optional[Member]:
    ident = identifier.strip()
    conds = [Member.member_code == ident, Member.barcode == ident, Member.email == ident.lower()]
    if ident.isdigit():
        conds.append(Member.id == int(ident))
    return db.query(Member).options(joinedload(Member.category)).filter(or_(*conds)).first()


def _resolve_copy(identifier: str, db: Session) -> Optional[BookCopy]:
    ident = identifier.strip()
    conds = [BookCopy.barcode == ident, BookCopy.accession_number == ident, BookCopy.rfid_tag == ident]
    if ident.isdigit():
        conds.append(BookCopy.id == int(ident))
    return db.query(BookCopy).options(joinedload(BookCopy.book)).filter(or_(*conds)).first()


def _sync_book_available(book: Book, db: Session) -> None:
    book.available_copies = db.query(BookCopy).filter(BookCopy.book_id == book.id, BookCopy.availability_status == "available").count()
    book.total_copies = db.query(BookCopy).filter(BookCopy.book_id == book.id, BookCopy.availability_status != "withdrawn").count()


def _serialize_issue(iss: BookIssue) -> dict:
    now = datetime.now()
    cat = iss.member.category if (iss.member and iss.member.category) else None
    fine_per_day = Decimal(cat.fine_per_day) if cat else Decimal("2.00")
    max_fine = Decimal(cat.max_fine_limit) if cat else Decimal("500.00")

    days_remaining = (iss.due_date.date() - now.date()).days if iss.status in ("issued", "overdue") else 0
    days_overdue = max(0, (now.date() - iss.due_date.date()).days) if iss.status in ("issued", "overdue") else 0
    estimated_fine = min(Decimal(days_overdue) * fine_per_day, max_fine) if days_overdue > 0 else Decimal("0.00")

    return {
        "id": iss.id,
        "issue_number": iss.issue_number,
        "copy_id": iss.copy_id,
        "accession_number": iss.copy.accession_number if iss.copy else None,
        "barcode": iss.copy.barcode if iss.copy else None,
        "book_id": iss.book_id,
        "book_title": iss.book.title if iss.book else None,
        "member_id": iss.member_id,
        "member_code": iss.member.member_code if iss.member else None,
        "member_name": iss.member.full_name if iss.member else None,
        "member_phone": iss.member.phone if iss.member else None,
        "member_email": iss.member.email if iss.member else None,
        "issue_date": iss.issue_date,
        "due_date": iss.due_date,
        "return_date": iss.return_date,
        "renewal_count": iss.renewal_count,
        "status": iss.status,
        "remarks": iss.remarks,
        "days_remaining": days_remaining,
        "days_overdue": days_overdue,
        "fine_per_day": float(fine_per_day),
        "max_fine_limit": float(max_fine),
        "estimated_fine": float(estimated_fine),
    }


@router.get("/member-lookup/{identifier}")
def lookup_member_for_issue(
    identifier: str,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    member = _resolve_member(identifier, db)
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    max_books = member.max_books_override or (member.category.max_books if member.category else 3)
    active_loans = db.query(BookIssue).filter(BookIssue.member_id == member.id, BookIssue.status.in_(["issued", "overdue"])).count()
    unpaid_fines = float(
        db.query(func.coalesce(func.sum(Fine.balance_amount), 0))
        .filter(Fine.member_id == member.id, Fine.status.in_(["unpaid", "partial"]))
        .scalar()
        or 0
    )
    max_fine_limit = float(member.category.max_fine_limit if member.category else Decimal("500.00"))
    loan_days = member.category.loan_days if member.category else 14

    block_reason = None
    if member.status != "active":
        block_reason = f"Member status is '{member.status}'"
    elif member.expiry_date < date.today():
        block_reason = "Membership expired"
    elif active_loans >= max_books:
        block_reason = f"Borrowing limit reached ({active_loans}/{max_books})"
    elif unpaid_fines >= max_fine_limit:
        block_reason = f"Unpaid fines ({unpaid_fines}) exceed limit ({max_fine_limit})"

    return {
        "id": member.id,
        "member_code": member.member_code,
        "barcode": member.barcode,
        "full_name": member.full_name,
        "email": member.email,
        "phone": member.phone,
        "category_name": member.category.name if member.category else None,
        "active_loans": active_loans,
        "max_books": max_books,
        "loan_days": loan_days,
        "unpaid_fines": unpaid_fines,
        "max_fine_limit": max_fine_limit,
        "expiry_date": member.expiry_date,
        "status": member.status,
        "can_borrow": block_reason is None,
        "block_reason": block_reason,
    }


@router.get("/copy-lookup/{identifier}")
def lookup_copy_for_issue(
    identifier: str,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    copy = _resolve_copy(identifier, db)
    if not copy or not copy.book:
        raise HTTPException(status_code=404, detail="Book copy not found")
    book = copy.book
    block_reason = None
    if book.is_reference_only:
        block_reason = "Reading-Room Only (Non-Issuable): Can only be read inside the library"
    elif copy.availability_status != "available":
        block_reason = f"Copy is currently '{copy.availability_status}'"
    return {
        "id": copy.id,
        "accession_number": copy.accession_number,
        "barcode": copy.barcode,
        "book_id": book.id,
        "title": book.title,
        "isbn13": book.isbn13,
        "call_number": book.call_number,
        "rack_number": copy.rack_number,
        "shelf_number": copy.shelf_number,
        "availability_status": copy.availability_status,
        "condition_status": copy.condition_status,
        "is_reference_only": book.is_reference_only,
        "issuable": block_reason is None,
        "block_reason": block_reason,
    }


@router.get("/overdue")
def list_overdue_loans(
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    now = datetime.now()
    rows = (
        db.query(BookIssue)
        .options(
            joinedload(BookIssue.book),
            joinedload(BookIssue.copy),
            joinedload(BookIssue.member).joinedload(Member.category),
        )
        .filter(BookIssue.status.in_(["issued", "overdue"]), BookIssue.due_date < now)
        .order_by(BookIssue.due_date.asc())
        .all()
    )
    changed = False
    for r in rows:
        if r.status == "issued":
            r.status = "overdue"
            changed = True
    if changed:
        db.commit()
    return [_serialize_issue(r) for r in rows]


@router.get("/my-fine-timeline")
def get_my_fine_timeline(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    member = (
        db.query(Member)
        .options(joinedload(Member.category))
        .filter(Member.user_id == current.id)
        .first()
    )
    if not member:
        return {
            "has_member_profile": False,
            "policy": {"fine_per_day": 2.0, "max_fine_limit": 500.0, "loan_days": 14, "max_renewals": 2},
            "summary": {"active_loans": 0, "overdue_loans": 0, "accrued_live_fine": 0.0, "assessed_unpaid_fine": 0.0},
            "timelines": [],
        }

    cat = member.category
    fine_per_day = float(cat.fine_per_day) if cat else 2.0
    max_fine_limit = float(cat.max_fine_limit) if cat else 500.0
    loan_days = cat.loan_days if cat else 14
    max_renewals = cat.max_renewals if cat else 2

    now = datetime.now()
    active_issues = (
        db.query(BookIssue)
        .options(joinedload(BookIssue.book), joinedload(BookIssue.copy))
        .filter(BookIssue.member_id == member.id, BookIssue.status.in_(["issued", "overdue"]))
        .order_by(BookIssue.due_date.asc())
        .all()
    )

    assessed_unpaid = float(
        db.query(func.coalesce(func.sum(Fine.balance_amount), 0))
        .filter(Fine.member_id == member.id, Fine.status.in_(["unpaid", "partial"]))
        .scalar()
        or 0
    )

    timelines = []
    total_accrued = 0.0
    overdue_cnt = 0

    for iss in active_issues:
        days_rem = (iss.due_date.date() - now.date()).days
        days_over = max(0, -days_rem)
        fine_started = days_over > 0
        if fine_started:
            overdue_cnt += 1
        accrued = min(days_over * fine_per_day, max_fine_limit) if fine_started else 0.0
        total_accrued += accrued

        if fine_started:
            stage = "fine_active"
        elif days_rem <= 2:
            stage = "due_soon"
        else:
            stage = "safe"

        fine_starts_on = (iss.due_date.date() + timedelta(days=1)).isoformat()
        total_span = max(1, (iss.due_date.date() - iss.issue_date.date()).days)
        elapsed_span = max(0, (now.date() - iss.issue_date.date()).days)
        progress_pct = min(100, int((elapsed_span / total_span) * 100))

        # 5-day forward fine projection
        projection = []
        for offset in range(0, 6):
            proj_date = now.date() + timedelta(days=offset)
            proj_over = max(0, (proj_date - iss.due_date.date()).days)
            projection.append({
                "date": proj_date.isoformat(),
                "days_overdue": proj_over,
                "projected_fine": round(min(proj_over * fine_per_day, max_fine_limit), 2),
            })

        timelines.append({
            "issue_id": iss.id,
            "issue_number": iss.issue_number,
            "book_title": iss.book.title if iss.book else "-",
            "accession_number": iss.copy.accession_number if iss.copy else "-",
            "issue_date": iss.issue_date,
            "due_date": iss.due_date,
            "fine_starts_on": fine_starts_on,
            "days_remaining": days_rem,
            "days_overdue": days_over,
            "fine_started": fine_started,
            "timeline_stage": stage,
            "accrued_fine": round(accrued, 2),
            "progress_pct": progress_pct,
            "can_renew": iss.renewal_count < max_renewals,
            "projection": projection,
        })

    return {
        "has_member_profile": True,
        "member_code": member.member_code,
        "policy": {
            "category_name": cat.name if cat else "Standard",
            "fine_per_day": fine_per_day,
            "max_fine_limit": max_fine_limit,
            "loan_days": loan_days,
            "max_renewals": max_renewals,
        },
        "summary": {
            "active_loans": len(active_issues),
            "overdue_loans": overdue_cnt,
            "accrued_live_fine": round(total_accrued, 2),
            "assessed_unpaid_fine": round(assessed_unpaid, 2),
        },
        "timelines": timelines,
    }


@router.get("/issues")
def list_issues(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    member_id: Optional[int] = None,
    limit: int = Query(default=150, le=500),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(BookIssue).options(
        joinedload(BookIssue.book),
        joinedload(BookIssue.copy),
        joinedload(BookIssue.member).joinedload(Member.category),
    )
    if current.role.code not in STAFF_ROLES:
        my_member = db.query(Member).filter(Member.user_id == current.id).first()
        if not my_member:
            return []
        query = query.filter(BookIssue.member_id == my_member.id)
    elif member_id:
        query = query.filter(BookIssue.member_id == member_id)

    if status_filter:
        query = query.filter(BookIssue.status == status_filter)
    rows = query.order_by(BookIssue.issue_date.desc()).limit(limit).all()

    # Refresh overdue flag on read if past due
    now = datetime.now()
    changed = False
    for r in rows:
        if r.status == "issued" and r.due_date < now:
            r.status = "overdue"
            changed = True
    if changed:
        db.commit()

    return [_serialize_issue(r) for r in rows]


@router.post("/issue", status_code=201)
def issue_book(
    payload: IssueBookRequest,
    request: Request,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    member = _resolve_member(payload.member_identifier, db)
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if member.status != "active":
        raise HTTPException(status_code=400, detail=f"Member account is '{member.status}' and cannot borrow")
    if member.expiry_date < date.today():
        raise HTTPException(status_code=400, detail="Membership has expired. Renew membership before issuing books.")

    copy = _resolve_copy(payload.copy_identifier, db)
    if not copy:
        raise HTTPException(status_code=404, detail="Book copy not found for provided barcode/accession number")
    book = copy.book
    if book.is_reference_only:
        raise HTTPException(status_code=400, detail="Reference-only items cannot be checked out")

    # Check if reserved for someone else
    ready_res = db.query(Reservation).filter(Reservation.book_id == book.id, Reservation.status == "ready").order_by(Reservation.queue_position.asc()).first()
    if copy.availability_status == "reserved":
        if not ready_res or ready_res.member_id != member.id:
            raise HTTPException(status_code=400, detail="This copy is held for another member's reservation")
    elif copy.availability_status != "available":
        raise HTTPException(status_code=400, detail=f"Copy is currently '{copy.availability_status}' and unavailable")

    max_books = member.max_books_override or (member.category.max_books if member.category else 3)
    active_loans = db.query(BookIssue).filter(BookIssue.member_id == member.id, BookIssue.status.in_(["issued", "overdue"])).count()
    if active_loans >= max_books:
        raise HTTPException(status_code=400, detail=f"Member has reached maximum borrowing limit ({max_books} books)")

    unpaid_fines = db.query(func.coalesce(func.sum(Fine.balance_amount), 0)).filter(Fine.member_id == member.id, Fine.status.in_(["unpaid", "partial"])).scalar() or Decimal("0.00")
    max_fine_limit = member.category.max_fine_limit if member.category else Decimal("500.00")
    if Decimal(str(unpaid_fines)) >= max_fine_limit:
        raise HTTPException(status_code=400, detail=f"Member has unpaid fines ({unpaid_fines}) exceeding limit ({max_fine_limit})")

    loan_days = payload.loan_days_override or (member.category.loan_days if member.category else 14)
    now = datetime.now()
    due = now + timedelta(days=loan_days)

    issue = BookIssue(
        issue_number=generate_code("ISS"),
        copy_id=copy.id,
        book_id=book.id,
        member_id=member.id,
        issued_by=staff.id,
        issue_date=now,
        due_date=due,
        status="issued",
        remarks=payload.remarks,
    )
    db.add(issue)
    copy.availability_status = "issued"

    # Fulfill ready reservation if this member had one
    if ready_res and ready_res.member_id == member.id:
        ready_res.status = "fulfilled"
        ready_res.fulfilled_at = now
        ready_res.copy_id = copy.id

    _sync_book_available(book, db)
    create_notification(
        db,
        notification_type="issue",
        title=f"Book Issued: {book.title}",
        message=f"Issued '{book.title}' ({copy.accession_number}). Due date: {due.strftime('%Y-%m-%d')}. Receipt: {issue.issue_number}",
        user_id=member.user_id,
        member_id=member.id,
        email_to=member.email,
    )
    log_audit(db, action="BOOK_ISSUED", module="circulation", user=staff, entity_type="book_issue", entity_id=issue.issue_number, details={"member": member.member_code, "copy": copy.barcode}, request=request)
    db.commit()
    db.refresh(issue)
    return _serialize_issue(issue)


@router.post("/return")
def return_book(
    payload: ReturnBookRequest,
    request: Request,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    ident = payload.issue_or_copy_identifier.strip()
    issue = (
        db.query(BookIssue)
        .options(joinedload(BookIssue.book), joinedload(BookIssue.copy), joinedload(BookIssue.member).joinedload(Member.category))
        .filter(BookIssue.status.in_(["issued", "overdue"]))
        .outerjoin(BookCopy)
        .filter(
            or_(
                BookIssue.issue_number == ident,
                BookCopy.barcode == ident,
                BookCopy.accession_number == ident,
                BookIssue.id == (int(ident) if ident.isdigit() else -1),
            )
        )
        .first()
    )
    if not issue:
        raise HTTPException(status_code=404, detail="Active issued transaction not found for provided identifier")

    now = datetime.now()
    days_overdue = max(0, (now.date() - issue.due_date.date()).days)
    cat = issue.member.category if issue.member else None
    fine_per_day = cat.fine_per_day if cat else Decimal("2.00")
    max_fine = cat.max_fine_limit if cat else Decimal("500.00")

    overdue_fine = min(Decimal(days_overdue) * fine_per_day, max_fine) if days_overdue > 0 else Decimal("0.00")
    extra_charge = payload.damage_charge or Decimal("0.00")

    if payload.condition_on_return == "lost" and extra_charge == Decimal("0.00"):
        mult_setting = db.query(LibrarySetting).filter(LibrarySetting.setting_key == "lost_book_multiplier").first()
        mult = Decimal(mult_setting.setting_value) if mult_setting else Decimal("1.5")
        extra_charge = (issue.book.price or Decimal("500.00")) * mult

    total_fine = overdue_fine + extra_charge
    ret = BookReturn(
        return_number=generate_code("RET"),
        issue_id=issue.id,
        copy_id=issue.copy_id,
        member_id=issue.member_id,
        returned_by=staff.id,
        return_date=now,
        days_overdue=days_overdue,
        fine_amount=overdue_fine,
        condition_on_return=payload.condition_on_return,
        damage_charge=extra_charge,
        notes=payload.notes,
    )
    db.add(ret)
    db.flush()

    issue.return_date = now
    issue.status = "lost" if payload.condition_on_return == "lost" else "returned"

    copy = issue.copy
    if payload.condition_on_return == "good":
        next_res = db.query(Reservation).filter(Reservation.book_id == issue.book_id, Reservation.status == "waiting").order_by(Reservation.queue_position.asc()).first()
        if next_res:
            copy.availability_status = "reserved"
            next_res.status = "ready"
            next_res.copy_id = copy.id
            next_res.notified_at = now
            next_res.expires_at = now + timedelta(hours=48)
            res_member = db.query(Member).filter(Member.id == next_res.member_id).first()
            if res_member:
                create_notification(
                    db,
                    notification_type="reservation",
                    title=f"Reserved Book Ready: {issue.book.title}",
                    message=f"Your reserved book '{issue.book.title}' is now available for pickup within 48 hours.",
                    user_id=res_member.user_id,
                    member_id=res_member.id,
                    email_to=res_member.email,
                )
        else:
            copy.availability_status = "available"
    elif payload.condition_on_return == "damaged":
        copy.condition_status = "damaged"
        copy.availability_status = "damaged"
    else:
        copy.condition_status = "lost"
        copy.availability_status = "lost"

    created_fine = None
    if total_fine > Decimal("0.00"):
        ftype = "lost" if payload.condition_on_return == "lost" else ("damage" if payload.condition_on_return == "damaged" and overdue_fine == 0 else "overdue")
        created_fine = Fine(
            fine_number=generate_code("FIN"),
            member_id=issue.member_id,
            issue_id=issue.id,
            return_id=ret.id,
            fine_type=ftype,
            amount=total_fine,
            balance_amount=total_fine,
            status="unpaid",
            reason=f"Return ({payload.condition_on_return}): {days_overdue} days overdue (fine {overdue_fine}) + condition charge ({extra_charge})",
        )
        db.add(created_fine)

    _sync_book_available(issue.book, db)
    create_notification(
        db,
        notification_type="return",
        title=f"Book Returned: {issue.book.title}",
        message=f"Returned '{issue.book.title}' ({copy.accession_number}). Overdue days: {days_overdue}. Fine assessed: {total_fine}.",
        user_id=issue.member.user_id if issue.member else None,
        member_id=issue.member_id,
        email_to=issue.member.email if issue.member else None,
    )
    log_audit(db, action="BOOK_RETURNED", module="circulation", user=staff, entity_type="book_return", entity_id=ret.return_number, details={"days_overdue": days_overdue, "fine": float(total_fine)}, request=request)
    db.commit()

    return {
        "return_number": ret.return_number,
        "issue_number": issue.issue_number,
        "days_overdue": days_overdue,
        "overdue_fine": float(overdue_fine),
        "damage_charge": float(extra_charge),
        "total_fine": float(total_fine),
        "fine_number": created_fine.fine_number if created_fine else None,
        "copy_status": copy.availability_status,
    }


@router.post("/renew")
def renew_book(
    payload: RenewBookRequest,
    request: Request,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    issue = (
        db.query(BookIssue)
        .options(joinedload(BookIssue.book), joinedload(BookIssue.member).joinedload(Member.category))
        .filter(BookIssue.id == payload.issue_id)
        .first()
    )
    if not issue:
        raise HTTPException(status_code=404, detail="Issue record not found")
    if current.role.code not in STAFF_ROLES:
        if not issue.member or issue.member.user_id != current.id:
            raise HTTPException(status_code=403, detail="You may only renew your own borrowed books")

    if issue.status not in ("issued", "overdue"):
        raise HTTPException(status_code=400, detail="Only active borrowed books can be renewed")

    cat = issue.member.category if issue.member else None
    max_renewals = cat.max_renewals if cat else 2
    if issue.renewal_count >= max_renewals:
        raise HTTPException(status_code=400, detail=f"Maximum renewal limit ({max_renewals}) reached")

    waiting_res = db.query(Reservation).filter(Reservation.book_id == issue.book_id, Reservation.status == "waiting").count()
    if waiting_res > 0:
        raise HTTPException(status_code=400, detail="Cannot renew: another member has reserved this title")

    days = payload.extra_days or (cat.loan_days if cat else 14)
    prev_due = issue.due_date
    new_due = max(datetime.now(), prev_due) + timedelta(days=days)
    issue.due_date = new_due
    issue.renewal_count += 1
    issue.status = "issued"

    ren = Renewal(
        issue_id=issue.id,
        member_id=issue.member_id,
        renewed_by=current.id,
        previous_due_date=prev_due,
        new_due_date=new_due,
        renewal_number=issue.renewal_count,
        notes=payload.notes,
    )
    db.add(ren)
    log_audit(db, action="BOOK_RENEWED", module="circulation", user=current, entity_type="book_issue", entity_id=issue.issue_number, details={"new_due": new_due.isoformat()}, request=request)
    db.commit()
    return {"issue_id": issue.id, "issue_number": issue.issue_number, "new_due_date": new_due, "renewal_count": issue.renewal_count}


@router.get("/issues/{issue_id}/receipt/pdf")
def issue_receipt_pdf(issue_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    issue = (
        db.query(BookIssue)
        .options(joinedload(BookIssue.book), joinedload(BookIssue.copy), joinedload(BookIssue.member))
        .filter(BookIssue.id == issue_id)
        .first()
    )
    if not issue:
        raise HTTPException(status_code=404, detail="Issue record not found")
    if current.role.code not in STAFF_ROLES and (not issue.member or issue.member.user_id != current.id):
        raise HTTPException(status_code=403, detail="Access denied")

    pdf = build_receipt_pdf(
        "BOOK CIRCULATION RECEIPT",
        issue.issue_number,
        [
            ("Member", f"{issue.member.full_name} ({issue.member.member_code})" if issue.member else "-"),
            ("Book Title", issue.book.title if issue.book else "-"),
            ("Accession / Barcode", f"{issue.copy.accession_number} / {issue.copy.barcode}" if issue.copy else "-"),
            ("Issue Date", issue.issue_date.strftime("%Y-%m-%d %H:%M")),
            ("Due Date", issue.due_date.strftime("%Y-%m-%d")),
            ("Return Date", issue.return_date.strftime("%Y-%m-%d %H:%M") if issue.return_date else "Active Loan"),
            ("Renewals Used", str(issue.renewal_count)),
            ("Status", issue.status.upper()),
        ],
    )
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{issue.issue_number}.pdf"'})


# ---------------- RESERVATIONS ----------------

@router.get("/reservations")
def list_reservations(current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Reservation).options(joinedload(Reservation.book), joinedload(Reservation.member))
    if current.role.code not in STAFF_ROLES:
        my_member = db.query(Member).filter(Member.user_id == current.id).first()
        if not my_member:
            return []
        q = q.filter(Reservation.member_id == my_member.id)
    rows = q.order_by(Reservation.reserved_at.desc()).all()
    return [
        {
            "id": r.id,
            "reservation_number": r.reservation_number,
            "book_id": r.book_id,
            "book_title": r.book.title if r.book else None,
            "member_id": r.member_id,
            "member_name": r.member.full_name if r.member else None,
            "member_code": r.member.member_code if r.member else None,
            "queue_position": r.queue_position,
            "status": r.status,
            "reserved_at": r.reserved_at,
            "expires_at": r.expires_at,
        }
        for r in rows
    ]


@router.post("/reservations", status_code=201)
def create_reservation(
    payload: ReservationCreateRequest,
    request: Request,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    book = db.query(Book).filter(Book.id == payload.book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    if current.role.code in STAFF_ROLES and payload.member_id:
        member = db.query(Member).options(joinedload(Member.category)).filter(Member.id == payload.member_id).first()
    else:
        member = db.query(Member).options(joinedload(Member.category)).filter(Member.user_id == current.id).first()

    if not member:
        raise HTTPException(status_code=404, detail="Active membership profile required to reserve books")
    if member.status != "active":
        raise HTTPException(status_code=400, detail="Only active members can reserve books")

    dup = db.query(Reservation).filter(Reservation.book_id == book.id, Reservation.member_id == member.id, Reservation.status.in_(["waiting", "ready"])).first()
    if dup:
        raise HTTPException(status_code=400, detail="You already have an active reservation for this title")

    res_limit = member.category.reservation_limit if member.category else 3
    active_cnt = db.query(Reservation).filter(Reservation.member_id == member.id, Reservation.status.in_(["waiting", "ready"])).count()
    if active_cnt >= res_limit:
        raise HTTPException(status_code=400, detail=f"Reservation limit ({res_limit}) reached")

    max_pos = db.query(func.coalesce(func.max(Reservation.queue_position), 0)).filter(Reservation.book_id == book.id, Reservation.status.in_(["waiting", "ready"])).scalar() or 0
    res = Reservation(
        reservation_number=generate_code("RES"),
        book_id=book.id,
        member_id=member.id,
        queue_position=int(max_pos) + 1,
        status="waiting",
        notes=payload.notes,
    )
    db.add(res)
    create_notification(
        db,
        notification_type="reservation",
        title=f"Reservation Confirmed: {book.title}",
        message=f"Reserved '{book.title}' at queue position #{res.queue_position}. Ref: {res.reservation_number}",
        user_id=member.user_id,
        member_id=member.id,
        email_to=member.email,
    )
    log_audit(db, action="RESERVATION_CREATED", module="circulation", user=current, entity_type="reservation", entity_id=res.reservation_number, request=request)
    db.commit()
    return {"id": res.id, "reservation_number": res.reservation_number, "queue_position": res.queue_position, "status": res.status}


@router.post("/reservations/{res_id}/cancel")
def cancel_reservation(res_id: int, request: Request, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    res = db.query(Reservation).filter(Reservation.id == res_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Reservation not found")
    if current.role.code not in STAFF_ROLES:
        member = db.query(Member).filter(Member.user_id == current.id).first()
        if not member or res.member_id != member.id:
            raise HTTPException(status_code=403, detail="Access denied")

    if res.status == "ready" and res.copy_id:
        cp = db.query(BookCopy).filter(BookCopy.id == res.copy_id).first()
        if cp and cp.availability_status == "reserved":
            cp.availability_status = "available"
            _sync_book_available(cp.book, db)

    res.status = "cancelled"
    res.cancelled_at = datetime.now()
    log_audit(db, action="RESERVATION_CANCELLED", module="circulation", user=current, entity_type="reservation", entity_id=res.reservation_number, request=request)
    db.commit()
    return {"id": res.id, "status": res.status}
