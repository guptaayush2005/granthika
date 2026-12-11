from datetime import date, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.core import User
from app.models.operations import Journal, JournalIssue
from app.schemas.operations import JournalCreate, JournalIssueCreate
from app.utils.deps import STAFF_ROLES, require_roles
from app.utils.security import generate_code

router = APIRouter(prefix="/api/serials", tags=["Serials Management"])


@router.get("")
def list_serials(serial_type: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Journal).options(joinedload(Journal.issues))
    if serial_type:
        q = q.filter(Journal.serial_type == serial_type)
    journals = q.order_by(Journal.title).all()
    today = date.today()
    return [
        {
            "id": j.id,
            "title": j.title,
            "issn": j.issn,
            "serial_type": j.serial_type,
            "frequency": j.frequency,
            "subscription_number": j.subscription_number,
            "subscription_start": j.subscription_start,
            "subscription_end": j.subscription_end,
            "annual_cost": float(j.annual_cost or 0),
            "language": j.language,
            "rack_location": j.rack_location,
            "status": j.status,
            "renewal_due_soon": bool(j.subscription_end and j.subscription_end <= today + timedelta(days=30)),
            "missing_issues": sum(1 for i in j.issues if i.status == "missing"),
            "issues": [
                {
                    "id": i.id,
                    "volume": i.volume,
                    "issue_number": i.issue_number,
                    "publication_date": i.publication_date,
                    "received_date": i.received_date,
                    "barcode": i.barcode,
                    "status": i.status,
                }
                for i in j.issues
            ],
        }
        for j in journals
    ]


@router.post("", status_code=201)
def create_serial(payload: JournalCreate, staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    j = Journal(
        title=payload.title.strip(),
        issn=payload.issn,
        serial_type=payload.serial_type,
        publisher_id=payload.publisher_id,
        subject_id=payload.subject_id,
        category_id=payload.category_id,
        frequency=payload.frequency,
        subscription_number=payload.subscription_number or generate_code("SUB"),
        subscription_start=payload.subscription_start,
        subscription_end=payload.subscription_end,
        annual_cost=payload.annual_cost,
        language=payload.language,
        rack_location=payload.rack_location,
        notes=payload.notes,
    )
    db.add(j)
    db.commit()
    db.refresh(j)
    return j


@router.post("/{journal_id}/issues", status_code=201)
def add_serial_issue(
    journal_id: int,
    payload: JournalIssueCreate,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    j = db.query(Journal).filter(Journal.id == journal_id).first()
    if not j:
        raise HTTPException(status_code=404, detail="Serial record not found")
    issue = JournalIssue(
        journal_id=journal_id,
        volume=payload.volume,
        issue_number=payload.issue_number,
        publication_date=payload.publication_date,
        received_date=payload.received_date or (date.today() if payload.status == "received" else None),
        barcode=generate_code("JRN").replace("-", ""),
        status=payload.status,
        notes=payload.notes,
    )
    db.add(issue)
    db.commit()
    db.refresh(issue)
    return issue


@router.put("/issues/{issue_id}/status")
def update_issue_status(
    issue_id: int,
    status: str = Query(..., pattern=r"^(expected|received|missing|bound)$"),
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    issue = db.query(JournalIssue).filter(JournalIssue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Journal issue not found")
    issue.status = status
    if status == "received" and not issue.received_date:
        issue.received_date = date.today()
    db.commit()
    return {"id": issue.id, "status": issue.status, "received_date": issue.received_date}
