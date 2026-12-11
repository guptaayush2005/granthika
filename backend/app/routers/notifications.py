from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.circulation import BookIssue
from app.models.core import User
from app.models.membership import Member
from app.models.operations import Notification
from app.services.notification_service import create_notification
from app.utils.deps import STAFF_ROLES, get_current_user, require_roles

router = APIRouter(prefix="/api/notifications", tags=["Notification Center"])


@router.get("")
def list_notifications(current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Notification)
    if current.role.code not in ("super_admin", "library_admin"):
        q = q.filter(Notification.user_id == current.id)
    rows = q.order_by(Notification.created_at.desc()).limit(100).all()
    unread = sum(1 for r in rows if not r.is_read)
    return {"unread_count": unread, "items": rows}


@router.post("/{notif_id}/read")
def mark_read(notif_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notif = db.query(Notification).filter(Notification.id == notif_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    if current.role.code not in ("super_admin", "library_admin") and notif.user_id != current.id:
        raise HTTPException(status_code=403, detail="Access denied")
    notif.is_read = True
    notif.read_at = datetime.now()
    db.commit()
    return {"id": notif.id, "is_read": True}


@router.post("/read-all")
def mark_all_read(current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == current.id, Notification.is_read == False).update(
        {"is_read": True, "read_at": datetime.now()}
    )
    db.commit()
    return {"message": "All notifications marked as read"}


@router.post("/dispatch-reminders")
def dispatch_due_and_overdue_reminders(
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    """Trigger due-soon and overdue alerts (in-app + SMTP if enabled)."""
    now = datetime.now()
    soon = now + timedelta(days=2)
    active = (
        db.query(BookIssue)
        .options(joinedload(BookIssue.book), joinedload(BookIssue.member))
        .filter(BookIssue.status.in_(["issued", "overdue"]))
        .all()
    )
    sent = 0
    for iss in active:
        if not iss.member:
            continue
        if iss.due_date < now:
            iss.status = "overdue"
            create_notification(
                db,
                notification_type="overdue",
                title=f"Overdue Alert: {iss.book.title if iss.book else iss.issue_number}",
                message=f"Loan {iss.issue_number} was due on {iss.due_date.strftime('%Y-%m-%d')}. Please return immediately.",
                user_id=iss.member.user_id,
                member_id=iss.member_id,
                email_to=iss.member.email,
            )
            sent += 1
        elif iss.due_date <= soon:
            create_notification(
                db,
                notification_type="due_reminder",
                title=f"Due Soon Reminder: {iss.book.title if iss.book else iss.issue_number}",
                message=f"Loan {iss.issue_number} is due on {iss.due_date.strftime('%Y-%m-%d')}.",
                user_id=iss.member.user_id,
                member_id=iss.member_id,
                email_to=iss.member.email,
            )
            sent += 1

    # Membership expiry reminders (next 15 days)
    expiring = db.query(Member).filter(Member.status == "active", Member.expiry_date <= (now.date() + timedelta(days=15))).all()
    for mem in expiring:
        create_notification(
            db,
            notification_type="membership_expiry",
            title="Membership Renewal Reminder",
            message=f"Your library membership ({mem.member_code}) expires on {mem.expiry_date}.",
            user_id=mem.user_id,
            member_id=mem.id,
            email_to=mem.email,
        )
        sent += 1

    db.commit()
    return {"reminders_dispatched": sent}
