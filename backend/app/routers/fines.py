from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.circulation import Fine, FinePayment
from app.models.core import User
from app.models.membership import Member
from app.schemas.circulation import FinePaymentRequest, FineWaiveRequest
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.services.pdf_service import build_receipt_pdf
from app.utils.deps import STAFF_ROLES, get_current_user, require_roles
from app.utils.security import generate_code

router = APIRouter(prefix="/api/fines", tags=["Fine Management"])


def _serialize_fine(f: Fine) -> dict:
    return {
        "id": f.id,
        "fine_number": f.fine_number,
        "member_id": f.member_id,
        "member_code": f.member.member_code if f.member else None,
        "member_name": f.member.full_name if f.member else None,
        "member_phone": f.member.phone if f.member else None,
        "member_email": f.member.email if f.member else None,
        "issue_id": f.issue_id,
        "fine_type": f.fine_type,
        "amount": float(f.amount),
        "paid_amount": float(f.paid_amount),
        "waived_amount": float(f.waived_amount),
        "balance_amount": float(f.balance_amount),
        "status": f.status,
        "reason": f.reason,
        "waiver_reason": f.waiver_reason,
        "created_at": f.created_at,
        "payments": [
            {
                "id": p.id,
                "receipt_number": p.receipt_number,
                "amount": float(p.amount),
                "payment_method": p.payment_method,
                "transaction_ref": p.transaction_ref,
                "payment_date": p.payment_date,
            }
            for p in f.payments
        ],
    }


@router.get("")
def list_fines(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    member_id: Optional[int] = None,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Fine).options(joinedload(Fine.member), joinedload(Fine.payments))
    if current.role.code not in STAFF_ROLES:
        my_member = db.query(Member).filter(Member.user_id == current.id).first()
        if not my_member:
            return []
        q = q.filter(Fine.member_id == my_member.id)
    elif member_id:
        q = q.filter(Fine.member_id == member_id)

    if status_filter:
        q = q.filter(Fine.status == status_filter)
    rows = q.order_by(Fine.created_at.desc()).all()
    return [_serialize_fine(f) for f in rows]


@router.post("/{fine_id}/pay")
def pay_fine(
    fine_id: int,
    payload: FinePaymentRequest,
    request: Request,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    fine = db.query(Fine).options(joinedload(Fine.member)).filter(Fine.id == fine_id).first()
    if not fine:
        raise HTTPException(status_code=404, detail="Fine record not found")
    if fine.status in ("paid", "waived"):
        raise HTTPException(status_code=400, detail="Fine is already settled")
    if payload.amount > fine.balance_amount:
        raise HTTPException(status_code=400, detail=f"Payment amount exceeds remaining balance ({fine.balance_amount})")

    payment = FinePayment(
        receipt_number=generate_code("PAY"),
        fine_id=fine.id,
        member_id=fine.member_id,
        collected_by=staff.id,
        amount=payload.amount,
        payment_method=payload.payment_method,
        transaction_ref=payload.transaction_ref,
        notes=payload.notes,
    )
    db.add(payment)
    fine.paid_amount = Decimal(fine.paid_amount) + payload.amount
    fine.balance_amount = Decimal(fine.amount) - Decimal(fine.paid_amount) - Decimal(fine.waived_amount)
    if fine.balance_amount <= Decimal("0.00"):
        fine.balance_amount = Decimal("0.00")
        fine.status = "paid"
    else:
        fine.status = "partial"

    create_notification(
        db,
        notification_type="fine",
        title=f"Fine Payment Receipt: {payment.receipt_number}",
        message=f"Received payment of {payload.amount} towards {fine.fine_number}. Remaining balance: {fine.balance_amount}.",
        user_id=fine.member.user_id if fine.member else None,
        member_id=fine.member_id,
        email_to=fine.member.email if fine.member else None,
    )
    log_audit(db, action="FINE_PAID", module="fines", user=staff, entity_type="fine", entity_id=fine.fine_number, details={"amount": float(payload.amount), "receipt": payment.receipt_number}, request=request)
    db.commit()
    db.refresh(payment)
    return {
        "receipt_number": payment.receipt_number,
        "payment_id": payment.id,
        "fine_status": fine.status,
        "balance_amount": float(fine.balance_amount),
    }


@router.post("/{fine_id}/waive")
def waive_fine(
    fine_id: int,
    payload: FineWaiveRequest,
    request: Request,
    approver: User = Depends(require_roles(("super_admin", "library_admin", "librarian"))),
    db: Session = Depends(get_db),
):
    fine = db.query(Fine).filter(Fine.id == fine_id).first()
    if not fine:
        raise HTTPException(status_code=404, detail="Fine record not found")
    if fine.status in ("paid", "waived"):
        raise HTTPException(status_code=400, detail="Fine is already settled")

    waive_amt = payload.waive_amount if payload.waive_amount is not None else fine.balance_amount
    if waive_amt > fine.balance_amount:
        raise HTTPException(status_code=400, detail="Waiver amount exceeds remaining balance")

    fine.waived_amount = Decimal(fine.waived_amount) + waive_amt
    fine.balance_amount = Decimal(fine.amount) - Decimal(fine.paid_amount) - Decimal(fine.waived_amount)
    fine.waived_by = approver.id
    fine.waiver_reason = payload.waiver_reason
    if fine.balance_amount <= Decimal("0.00"):
        fine.balance_amount = Decimal("0.00")
        fine.status = "waived" if fine.paid_amount == 0 else "paid"
    else:
        fine.status = "partial"

    log_audit(db, action="FINE_WAIVED", module="fines", user=approver, entity_type="fine", entity_id=fine.fine_number, details={"waived": float(waive_amt), "reason": payload.waiver_reason}, request=request)
    db.commit()
    return {"fine_number": fine.fine_number, "status": fine.status, "balance_amount": float(fine.balance_amount)}


@router.get("/payments/{payment_id}/receipt/pdf")
def payment_receipt_pdf(payment_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pay = db.query(FinePayment).filter(FinePayment.id == payment_id).first()
    if not pay:
        raise HTTPException(status_code=404, detail="Payment not found")
    member = db.query(Member).filter(Member.id == pay.member_id).first()
    if current.role.code not in STAFF_ROLES and (not member or member.user_id != current.id):
        raise HTTPException(status_code=403, detail="Access denied")
    fine = db.query(Fine).filter(Fine.id == pay.fine_id).first()

    pdf = build_receipt_pdf(
        "FINE PAYMENT RECEIPT",
        pay.receipt_number,
        [
            ("Member", f"{member.full_name} ({member.member_code})" if member else "-"),
            ("Fine Reference", fine.fine_number if fine else "-"),
            ("Fine Type", fine.fine_type.upper() if fine else "-"),
            ("Amount Paid", f"{pay.amount:.2f}"),
            ("Payment Method", pay.payment_method.upper()),
            ("Transaction Ref", pay.transaction_ref or "-"),
            ("Payment Date", pay.payment_date.strftime("%Y-%m-%d %H:%M")),
            ("Remaining Balance", f"{fine.balance_amount:.2f}" if fine else "0.00"),
        ],
    )
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{pay.receipt_number}.pdf"'})
