from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.catalog import BookCopy
from app.models.core import User
from app.models.membership import Member
from app.models.operations import BarcodeRecord, InventoryVerification, InventoryVerificationItem
from app.schemas.operations import InventoryScanRequest, InventoryVerificationCreate
from app.services.audit_service import log_audit
from app.services.barcode_service import generate_barcode_image, generate_qr_image, register_barcode_record
from app.utils.deps import STAFF_ROLES, require_roles
from app.utils.security import generate_code

router = APIRouter(prefix="/api/inventory", tags=["Barcode, RFID & Inventory"])


# ---------------- BARCODE / QR / RFID ----------------

@router.get("/barcode/scan/{code}")
def scan_barcode_or_rfid(code: str, staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    clean = code.strip()
    copy = db.query(BookCopy).options(joinedload(BookCopy.book)).filter(
        or_(BookCopy.barcode == clean, BookCopy.accession_number == clean, BookCopy.rfid_tag == clean)
    ).first()
    if copy:
        return {
            "entity_type": "book_copy",
            "id": copy.id,
            "barcode": copy.barcode,
            "accession_number": copy.accession_number,
            "rfid_tag": copy.rfid_tag,
            "book_id": copy.book_id,
            "title": copy.book.title if copy.book else None,
            "rack_number": copy.rack_number,
            "shelf_number": copy.shelf_number,
            "availability_status": copy.availability_status,
            "condition_status": copy.condition_status,
        }

    member = db.query(Member).filter(or_(Member.barcode == clean, Member.member_code == clean)).first()
    if member:
        return {
            "entity_type": "member",
            "id": member.id,
            "member_code": member.member_code,
            "barcode": member.barcode,
            "full_name": member.full_name,
            "status": member.status,
            "expiry_date": member.expiry_date,
        }

    raise HTTPException(status_code=404, detail="No book copy or member matched scanned barcode/RFID")


@router.post("/barcode/generate/copy/{copy_id}")
def generate_copy_codes(copy_id: int, rfid_tag: Optional[str] = None, staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    copy = db.query(BookCopy).options(joinedload(BookCopy.book)).filter(BookCopy.id == copy_id).first()
    if not copy:
        raise HTTPException(status_code=404, detail="Book copy not found")

    if rfid_tag:
        copy.rfid_tag = rfid_tag.strip()

    bc_path = generate_barcode_image(copy.barcode)
    qr_path = generate_qr_image(f"EGRANTHALAYA|COPY|{copy.accession_number}|{copy.barcode}", copy.barcode)
    register_barcode_record(db, copy.barcode, "barcode", "book_copy", copy.id, bc_path, generated_by=staff.id, rfid_uid=copy.rfid_tag)
    db.commit()
    return {
        "copy_id": copy.id,
        "accession_number": copy.accession_number,
        "barcode": copy.barcode,
        "rfid_tag": copy.rfid_tag,
        "barcode_url": bc_path,
        "qr_code_url": qr_path,
    }


@router.get("/barcodes")
def list_barcode_records(staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    return db.query(BarcodeRecord).order_by(BarcodeRecord.created_at.desc()).limit(200).all()


# ---------------- STOCK VERIFICATION & RECONCILIATION ----------------

@router.get("/verifications")
def list_verifications(staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    return db.query(InventoryVerification).order_by(InventoryVerification.created_at.desc()).all()


@router.post("/verifications", status_code=201)
def start_verification(
    payload: InventoryVerificationCreate,
    request: Request,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    copy_q = db.query(BookCopy).filter(BookCopy.availability_status != "withdrawn")
    if payload.branch_id:
        copy_q = copy_q.filter(BookCopy.branch_id == payload.branch_id)
    if payload.rack_filter:
        copy_q = copy_q.filter(BookCopy.rack_number.ilike(f"{payload.rack_filter.strip()}%"))

    copies = copy_q.all()
    ver = InventoryVerification(
        verification_code=generate_code("INV"),
        title=payload.title.strip(),
        library_id=1,
        branch_id=payload.branch_id,
        rack_filter=payload.rack_filter,
        conducted_by=staff.id,
        total_expected=len(copies),
        total_verified=0,
        total_missing=len(copies),
        total_damaged=0,
        status="in_progress",
        notes=payload.notes,
    )
    db.add(ver)
    db.flush()

    for c in copies:
        db.add(
            InventoryVerificationItem(
                verification_id=ver.id,
                copy_id=c.id,
                expected_status=c.availability_status,
                found_status="missing",
            )
        )

    log_audit(db, action="INVENTORY_STARTED", module="inventory", user=staff, entity_type="inventory_verification", entity_id=ver.verification_code, request=request)
    db.commit()
    db.refresh(ver)
    return ver


@router.get("/verifications/{ver_id}")
def get_verification_detail(ver_id: int, staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    ver = db.query(InventoryVerification).options(joinedload(InventoryVerification.items).joinedload(InventoryVerificationItem.copy).joinedload(BookCopy.book)).filter(InventoryVerification.id == ver_id).first()
    if not ver:
        raise HTTPException(status_code=404, detail="Inventory verification session not found")
    return {
        "id": ver.id,
        "verification_code": ver.verification_code,
        "title": ver.title,
        "rack_filter": ver.rack_filter,
        "total_expected": ver.total_expected,
        "total_verified": ver.total_verified,
        "total_missing": ver.total_missing,
        "total_damaged": ver.total_damaged,
        "status": ver.status,
        "items": [
            {
                "id": it.id,
                "copy_id": it.copy_id,
                "accession_number": it.copy.accession_number if it.copy else None,
                "barcode": it.copy.barcode if it.copy else None,
                "rack_number": it.copy.rack_number if it.copy else None,
                "shelf_number": it.copy.shelf_number if it.copy else None,
                "book_title": it.copy.book.title if (it.copy and it.copy.book) else None,
                "expected_status": it.expected_status,
                "found_status": it.found_status,
                "verified_at": it.verified_at,
            }
            for it in ver.items
        ],
    }


@router.post("/verifications/{ver_id}/scan")
def scan_inventory_item(
    ver_id: int,
    payload: InventoryScanRequest,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    ver = db.query(InventoryVerification).filter(InventoryVerification.id == ver_id).first()
    if not ver:
        raise HTTPException(status_code=404, detail="Verification session not found")

    ident = payload.barcode_or_accession.strip()
    copy = db.query(BookCopy).filter(or_(BookCopy.barcode == ident, BookCopy.accession_number == ident, BookCopy.rfid_tag == ident)).first()
    if not copy:
        raise HTTPException(status_code=404, detail="Book copy not found")

    item = db.query(InventoryVerificationItem).filter(InventoryVerificationItem.verification_id == ver_id, InventoryVerificationItem.copy_id == copy.id).first()
    if not item:
        item = InventoryVerificationItem(verification_id=ver_id, copy_id=copy.id, expected_status=copy.availability_status)
        db.add(item)
        ver.total_expected += 1

    item.found_status = payload.found_status
    item.scanned_barcode = copy.barcode
    item.verified_by = staff.id
    item.verified_at = datetime.now()
    item.notes = payload.notes

    all_items = db.query(InventoryVerificationItem).filter(InventoryVerificationItem.verification_id == ver_id).all()
    ver.total_verified = sum(1 for x in all_items if x.verified_at is not None)
    ver.total_missing = sum(1 for x in all_items if x.found_status == "missing")
    ver.total_damaged = sum(1 for x in all_items if x.found_status == "damaged")
    db.commit()
    return {"verification_code": ver.verification_code, "copy_barcode": copy.barcode, "found_status": item.found_status, "total_verified": ver.total_verified, "total_missing": ver.total_missing}


@router.post("/verifications/{ver_id}/reconcile")
def reconcile_verification(ver_id: int, request: Request, staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    ver = db.query(InventoryVerification).options(joinedload(InventoryVerification.items)).filter(InventoryVerification.id == ver_id).first()
    if not ver:
        raise HTTPException(status_code=404, detail="Verification session not found")

    for item in ver.items:
        copy = db.query(BookCopy).filter(BookCopy.id == item.copy_id).first()
        if not copy:
            continue
        if item.found_status == "damaged":
            copy.condition_status = "damaged"
            copy.availability_status = "damaged"
        elif item.found_status == "lost":
            copy.condition_status = "lost"
            copy.availability_status = "lost"
        elif item.found_status == "withdrawn":
            copy.condition_status = "withdrawn"
            copy.availability_status = "withdrawn"

    ver.status = "reconciled"
    ver.completed_at = datetime.now()
    log_audit(db, action="INVENTORY_RECONCILED", module="inventory", user=staff, entity_type="inventory_verification", entity_id=ver.verification_code, request=request)
    db.commit()
    return {"verification_code": ver.verification_code, "status": ver.status}


@router.get("/rack-summary")
def rack_shelf_summary(staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    copies = db.query(BookCopy).all()
    summary = {}
    for c in copies:
        key = f"{c.rack_number or 'Unassigned'} / {c.shelf_number or '-'}"
        bucket = summary.setdefault(key, {"rack_shelf": key, "total": 0, "available": 0, "issued": 0, "damaged_lost": 0})
        bucket["total"] += 1
        if c.availability_status == "available":
            bucket["available"] += 1
        elif c.availability_status == "issued":
            bucket["issued"] += 1
        elif c.availability_status in ("damaged", "lost"):
            bucket["damaged_lost"] += 1
    return sorted(summary.values(), key=lambda x: x["rack_shelf"])
