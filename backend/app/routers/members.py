from datetime import date, timedelta
from io import BytesIO
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
import pandas as pd
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.circulation import BookIssue, Fine
from app.models.core import Role, User
from app.models.membership import Member, MembershipCategory
from app.schemas.membership import MemberCreate, MemberUpdate
from app.services.audit_service import log_audit
from app.services.barcode_service import generate_barcode_image, generate_qr_image, register_barcode_record
from app.services.pdf_service import build_receipt_pdf
from app.utils.deps import STAFF_ROLES, get_current_user, require_roles
from app.utils.security import generate_code, hash_password

router = APIRouter(prefix="/api/members", tags=["Membership Management"])


def _serialize_member(m: Member) -> dict:
    return {
        "id": m.id,
        "user_id": m.user_id,
        "member_code": m.member_code,
        "barcode": m.barcode,
        "qr_code_path": m.qr_code_path,
        "category_id": m.category_id,
        "category_name": m.category.name if m.category else None,
        "category_code": m.category.code if m.category else None,
        "max_books": m.max_books_override or (m.category.max_books if m.category else 3),
        "loan_days": m.category.loan_days if m.category else 14,
        "department_id": m.department_id,
        "department_name": m.department.name if m.department else None,
        "full_name": m.full_name,
        "enrollment_number": m.enrollment_number,
        "course": m.course,
        "designation": m.designation,
        "email": m.email,
        "phone": m.phone,
        "address": m.address,
        "issue_date": m.issue_date,
        "expiry_date": m.expiry_date,
        "status": m.status,
        "created_at": m.created_at,
    }


@router.get("/categories")
def list_membership_categories(db: Session = Depends(get_db)):
    return db.query(MembershipCategory).order_by(MembershipCategory.id).all()


@router.get("/import/template")
def download_members_import_template(
    member_type: str = Query(default="all", pattern=r"^(all|student|faculty)$"),
    user: User = Depends(require_roles(STAFF_ROLES)),
):
    if member_type == "student":
        csv_sample = (
            "full_name,email,enrollment_number,course,phone,category_code\n"
            "\"Ananya Sharma\",\"ananya.sharma@nidgt.ac.in\",\"2026CSE101\",\"B.Tech CSE\",\"+91-9811000011\",UG_STUDENT\n"
            "\"Rohan Kapoor\",\"rohan.kapoor@nidgt.ac.in\",\"2026MT042\",\"M.Tech AI\",\"+91-9811000015\",PG_STUDENT\n"
        )
        fname = "students_import_template.csv"
    elif member_type == "faculty":
        csv_sample = (
            "full_name,email,enrollment_number,course,designation,phone,category_code\n"
            "\"Dr. Rajesh Verma\",\"rajesh.verma@nidgt.ac.in\",\"FAC-ECE-022\",\"Electronics Engineering\",\"Professor\",\"+91-9811000022\",FACULTY\n"
            "\"Prof. Kavita Nair\",\"kavita.nair@nidgt.ac.in\",\"FAC-CSE-031\",\"Computer Science\",\"Associate Professor\",\"+91-9811000023\",FACULTY\n"
        )
        fname = "faculty_import_template.csv"
    else:
        csv_sample = (
            "full_name,email,enrollment_number,course,designation,phone,category_code\n"
            "\"Ananya Sharma\",\"ananya.sharma@nidgt.ac.in\",\"2026CSE101\",\"B.Tech CSE\",\"Student\",\"+91-9811000011\",UG_STUDENT\n"
            "\"Dr. Rajesh Verma\",\"rajesh.verma@nidgt.ac.in\",\"FAC-ECE-022\",\"Electronics Engineering\",\"Professor\",\"+91-9811000022\",FACULTY\n"
        )
        fname = "members_import_template.csv"
    return Response(
        content=csv_sample.encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("")
def list_members(
    q: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    category_id: Optional[int] = None,
    member_group: Optional[str] = Query(default=None, pattern=r"^(student|faculty|other)$"),
    limit: int = Query(default=200, le=500),
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    query = db.query(Member).options(joinedload(Member.category), joinedload(Member.department))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Member.full_name.ilike(like),
                Member.member_code.ilike(like),
                Member.barcode.ilike(like),
                Member.enrollment_number.ilike(like),
                Member.email.ilike(like),
            )
        )
    if status_filter:
        query = query.filter(Member.status == status_filter)
    if category_id:
        query = query.filter(Member.category_id == category_id)
    if member_group == "student":
        query = query.join(MembershipCategory).filter(MembershipCategory.code.in_(["UG_STUDENT", "PG_STUDENT"]))
    elif member_group == "faculty":
        query = query.join(MembershipCategory).filter(MembershipCategory.code == "FACULTY")
    elif member_group == "other":
        query = query.join(MembershipCategory).filter(MembershipCategory.code.in_(["STAFF", "GUEST"]))
    members = query.order_by(Member.created_at.desc()).limit(limit).all()
    return [_serialize_member(m) for m in members]


@router.post("", status_code=201)
def create_member(
    payload: MemberCreate,
    request: Request,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    cat = db.query(MembershipCategory).filter(MembershipCategory.id == payload.category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Membership category not found")

    if db.query(Member).filter(Member.email == payload.email.strip().lower()).first():
        raise HTTPException(status_code=400, detail="A member with this email already exists")

    user_id = None
    if payload.create_user_account:
        uname = (payload.username or payload.email.split("@")[0]).strip()
        if db.query(User).filter(or_(User.username == uname, User.email == payload.email.lower())).first():
            raise HTTPException(status_code=400, detail="User account already exists for username/email")
        rcode = "faculty" if cat.code == "FACULTY" else ("guest" if cat.code == "GUEST" else "student")
        role = db.query(Role).filter(Role.code == rcode).first()
        new_u = User(
            username=uname,
            email=payload.email.strip().lower(),
            password_hash=hash_password(payload.password or "Library@123"),
            full_name=payload.full_name.strip(),
            phone=payload.phone,
            role_id=role.id,
            library_id=payload.library_id,
            branch_id=payload.branch_id,
            department_id=payload.department_id,
            is_active=True,
            is_approved=True,
            is_verified=True,
        )
        db.add(new_u)
        db.flush()
        user_id = new_u.id

    issue_dt = payload.issue_date or date.today()
    expiry_dt = payload.expiry_date or (issue_dt + timedelta(days=cat.validity_months * 30))
    m_code = generate_code("MEM")
    bc = generate_code("MBR").replace("-", "")

    member = Member(
        user_id=user_id,
        member_code=m_code,
        barcode=bc,
        category_id=cat.id,
        library_id=payload.library_id,
        branch_id=payload.branch_id,
        department_id=payload.department_id,
        full_name=payload.full_name.strip(),
        enrollment_number=payload.enrollment_number,
        course=payload.course,
        designation=payload.designation,
        email=payload.email.strip().lower(),
        phone=payload.phone,
        address=payload.address,
        issue_date=issue_dt,
        expiry_date=expiry_dt,
        status=payload.status,
        max_books_override=payload.max_books_override,
        notes=payload.notes,
    )
    db.add(member)
    db.flush()

    qr_path = generate_qr_image(f"EGRANTHALAYA|MEM|{member.member_code}|{member.barcode}", member.member_code)
    bc_path = generate_barcode_image(member.barcode)
    member.qr_code_path = qr_path
    register_barcode_record(db, member.barcode, "barcode", "member", member.id, bc_path, generated_by=user.id)

    log_audit(db, action="MEMBER_CREATED", module="membership", user=user, entity_type="member", entity_id=member.id, request=request)
    db.commit()
    db.refresh(member)
    return _serialize_member(member)


@router.get("/{member_id}")
def get_member(member_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    member = db.query(Member).options(joinedload(Member.category), joinedload(Member.department)).filter(Member.id == member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if current.role.code not in STAFF_ROLES and member.user_id != current.id:
        raise HTTPException(status_code=403, detail="Access denied")
    return _serialize_member(member)


@router.put("/{member_id}")
def update_member(
    member_id: int,
    payload: MemberUpdate,
    request: Request,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    member = db.query(Member).filter(Member.id == member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    for field in ("category_id", "branch_id", "department_id", "full_name", "enrollment_number", "course", "designation", "email", "phone", "address", "expiry_date", "status", "max_books_override", "notes"):
        val = getattr(payload, field)
        if val is not None:
            setattr(member, field, val)
    log_audit(db, action="MEMBER_UPDATED", module="membership", user=user, entity_type="member", entity_id=member.id, request=request)
    db.commit()
    db.refresh(member)
    return _serialize_member(member)


@router.post("/{member_id}/renew")
def renew_membership(
    member_id: int,
    months: int = Query(default=12, ge=1, le=60),
    request: Request = None,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    member = db.query(Member).filter(Member.id == member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    base_date = max(date.today(), member.expiry_date)
    member.expiry_date = base_date + timedelta(days=months * 30)
    member.status = "active"
    log_audit(db, action="MEMBERSHIP_RENEWED", module="membership", user=user, entity_type="member", entity_id=member.id, details={"months": months}, request=request)
    db.commit()
    return {"id": member.id, "expiry_date": member.expiry_date, "status": member.status}


@router.post("/{member_id}/status")
def change_membership_status(
    member_id: int,
    new_status: str = Query(..., pattern=r"^(active|suspended|expired|cancelled)$"),
    request: Request = None,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    member = db.query(Member).filter(Member.id == member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    member.status = new_status
    log_audit(db, action="MEMBERSHIP_STATUS_CHANGED", module="membership", user=user, entity_type="member", entity_id=member.id, details={"status": new_status}, request=request)
    db.commit()
    return {"id": member.id, "status": member.status}


@router.get("/{member_id}/card")
def get_member_card(member_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    member = db.query(Member).options(joinedload(Member.category), joinedload(Member.department)).filter(Member.id == member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if current.role.code not in STAFF_ROLES and member.user_id != current.id:
        raise HTTPException(status_code=403, detail="Access denied")

    qr_path = member.qr_code_path or generate_qr_image(f"EGRANTHALAYA|MEM|{member.member_code}|{member.barcode}", member.member_code)
    bc_path = generate_barcode_image(member.barcode)
    if not member.qr_code_path:
        member.qr_code_path = qr_path
        db.commit()

    return {
        **_serialize_member(member),
        "qr_code_url": qr_path,
        "barcode_url": bc_path,
    }


@router.get("/{member_id}/card/pdf")
def download_member_card_pdf(member_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    member = db.query(Member).options(joinedload(Member.category), joinedload(Member.department)).filter(Member.id == member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if current.role.code not in STAFF_ROLES and member.user_id != current.id:
        raise HTTPException(status_code=403, detail="Access denied")

    pdf_bytes = build_receipt_pdf(
        "OFFICIAL LIBRARY MEMBERSHIP CARD",
        member.member_code,
        [
            ("Full Name", member.full_name),
            ("Member ID", member.member_code),
            ("Barcode", member.barcode),
            ("Category", member.category.name if member.category else "-"),
            ("Department", member.department.name if member.department else "-"),
            ("Enrollment / ID", member.enrollment_number or "-"),
            ("Borrowing Limit", str(member.max_books_override or (member.category.max_books if member.category else 3))),
            ("Valid Until", str(member.expiry_date)),
            ("Status", member.status.upper()),
        ],
    )
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{member.member_code}_card.pdf"'})


@router.get("/{member_id}/history")
def get_member_history(member_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    member = db.query(Member).filter(Member.id == member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if current.role.code not in STAFF_ROLES and member.user_id != current.id:
        raise HTTPException(status_code=403, detail="Access denied")

    issues = db.query(BookIssue).options(joinedload(BookIssue.book), joinedload(BookIssue.copy)).filter(BookIssue.member_id == member_id).order_by(BookIssue.issue_date.desc()).all()
    fines = db.query(Fine).filter(Fine.member_id == member_id).order_by(Fine.created_at.desc()).all()
    return {
        "member_id": member_id,
        "issues": [
            {
                "id": i.id,
                "issue_number": i.issue_number,
                "book_title": i.book.title if i.book else None,
                "accession_number": i.copy.accession_number if i.copy else None,
                "issue_date": i.issue_date,
                "due_date": i.due_date,
                "return_date": i.return_date,
                "status": i.status,
            }
            for i in issues
        ],
        "fines": [
            {
                "id": f.id,
                "fine_number": f.fine_number,
                "fine_type": f.fine_type,
                "amount": float(f.amount),
                "balance_amount": float(f.balance_amount),
                "status": f.status,
                "reason": f.reason,
                "created_at": f.created_at,
            }
            for f in fines
        ],
    }


@router.post("/import")
async def bulk_import_members(
    file: UploadFile = File(...),
    default_category_code: Optional[str] = Form(None),
    override_category: bool = Form(False),
    request: Request = None,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    """Bulk import members from CSV or Excel (.xlsx/.xls). Required columns: full_name, email."""
    fname = (file.filename or "").lower()
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    try:
        if fname.endswith(".csv"):
            df = pd.read_csv(BytesIO(raw))
        elif fname.endswith((".xlsx", ".xls")):
            df = pd.read_excel(BytesIO(raw))
        else:
            raise HTTPException(status_code=400, detail="Only .csv, .xlsx, or .xls files are supported")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse import file: {exc}")

    df.columns = [str(c).strip().lower() for c in df.columns]
    if "full_name" not in df.columns or "email" not in df.columns:
        raise HTTPException(status_code=400, detail="Import file must contain 'full_name' and 'email' columns")

    cats = {c.code.upper(): c for c in db.query(MembershipCategory).all()}
    fallback_code = (default_category_code or "UG_STUDENT").strip().upper()
    default_cat = cats.get(fallback_code) or cats.get("UG_STUDENT") or next(iter(cats.values()))

    imported = 0
    skipped = 0
    errors = []

    for idx, row in df.iterrows():
        email = str(row.get("email", "")).strip().lower()
        name = str(row.get("full_name", "")).strip()
        if not email or not name or email == "nan":
            skipped += 1
            continue
        if db.query(Member).filter(Member.email == email).first():
            skipped += 1
            continue

        row_cat_raw = row.get("category_code")
        row_cat_code = str(row_cat_raw).strip().upper() if (row_cat_raw is not None and pd.notna(row_cat_raw) and str(row_cat_raw).strip()) else ""
        if override_category and default_category_code:
            cat = default_cat
        elif row_cat_code and row_cat_code in cats:
            cat = cats[row_cat_code]
        else:
            cat = default_cat

        today = date.today()
        m_code = generate_code("MEM") + f"-{idx+1}"
        bc = generate_code("MBR").replace("-", "") + f"{idx+1}"
        try:
            m = Member(
                member_code=m_code[:50],
                barcode=bc[:64],
                category_id=cat.id,
                library_id=1,
                branch_id=1,
                full_name=name[:150],
                enrollment_number=str(row.get("enrollment_number", "")).strip() or None if pd.notna(row.get("enrollment_number")) else None,
                course=str(row.get("course", "")).strip() or None if pd.notna(row.get("course")) else None,
                designation=str(row.get("designation", "")).strip() or None if pd.notna(row.get("designation")) else None,
                email=email[:150],
                phone=str(row.get("phone", "")).strip() or None if pd.notna(row.get("phone")) else None,
                issue_date=today,
                expiry_date=today + timedelta(days=cat.validity_months * 30),
                status="active",
            )
            db.add(m)
            imported += 1
        except Exception as exc:
            errors.append(f"Row {idx + 2}: {exc}")

    log_audit(db, action="MEMBERS_BULK_IMPORTED", module="membership", user=user, details={"imported": imported, "skipped": skipped, "default_category": fallback_code}, request=request)
    db.commit()
    return {"imported": imported, "skipped": skipped, "category_used": default_cat.code, "errors": errors}
