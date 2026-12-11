from datetime import datetime, timedelta
from io import BytesIO
from fastapi import APIRouter, Depends, HTTPException, Query, Response
import pandas as pd
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.catalog import Book, BookCopy, Category
from app.models.circulation import BookIssue, BookReturn, Fine, FinePayment, Reservation
from app.models.core import Department, User
from app.models.membership import Member
from app.models.operations import PurchaseOrder, PurchaseRequest
from app.services.pdf_service import build_table_pdf
from app.utils.deps import STAFF_ROLES, get_current_user, require_roles

router = APIRouter(prefix="/api/reports", tags=["Reports & Analytics"])


@router.get("/dashboard")
def get_dashboard_analytics(current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    total_books = db.query(func.count(Book.id)).scalar() or 0
    total_copies = db.query(func.count(BookCopy.id)).filter(BookCopy.availability_status != "withdrawn").scalar() or 0
    available_books = db.query(func.count(BookCopy.id)).filter(BookCopy.availability_status == "available").scalar() or 0
    issued_books = db.query(func.count(BookCopy.id)).filter(BookCopy.availability_status == "issued").scalar() or 0
    total_members = db.query(func.count(Member.id)).scalar() or 0
    active_members = db.query(func.count(Member.id)).filter(Member.status == "active").scalar() or 0
    overdue_books = db.query(func.count(BookIssue.id)).filter(
        BookIssue.status.in_(["issued", "overdue"]),
        BookIssue.due_date < datetime.now(),
    ).scalar() or 0
    pending_reservations = db.query(func.count(Reservation.id)).filter(Reservation.status.in_(["waiting", "ready"])).scalar() or 0

    fine_collected = float(db.query(func.coalesce(func.sum(FinePayment.amount), 0)).scalar() or 0)
    fine_pending = float(db.query(func.coalesce(func.sum(Fine.balance_amount), 0)).filter(Fine.status.in_(["unpaid", "partial"])).scalar() or 0)

    # Monthly issues & returns (last 6 months)
    six_months_ago = datetime.now() - timedelta(days=180)
    issues = db.query(BookIssue.issue_date).filter(BookIssue.issue_date >= six_months_ago).all()
    returns = db.query(BookReturn.return_date).filter(BookReturn.return_date >= six_months_ago).all()

    months_map: dict[str, dict] = {}
    for i in range(5, -1, -1):
        dt = datetime.now() - timedelta(days=i * 30)
        key = dt.strftime("%Y-%m")
        months_map[key] = {"month": dt.strftime("%b %Y"), "issues": 0, "returns": 0}

    for (dt,) in issues:
        k = dt.strftime("%Y-%m")
        if k in months_map:
            months_map[k]["issues"] += 1
    for (dt,) in returns:
        k = dt.strftime("%Y-%m")
        if k in months_map:
            months_map[k]["returns"] += 1

    # Category distribution
    cat_rows = (
        db.query(Category.name, func.count(Book.id))
        .outerjoin(Book, Book.category_id == Category.id)
        .group_by(Category.id, Category.name)
        .all()
    )
    category_distribution = [{"category": name, "count": int(cnt)} for name, cnt in cat_rows]

    # Department-wise member & issue stats
    dept_rows = (
        db.query(Department.name, func.count(Member.id))
        .outerjoin(Member, Member.department_id == Department.id)
        .group_by(Department.id, Department.name)
        .all()
    )
    department_stats = [{"department": name, "members": int(cnt)} for name, cnt in dept_rows]

    # Popular books (by issue count + is_popular)
    pop_rows = (
        db.query(Book.id, Book.title, Book.available_copies, Book.total_copies, func.count(BookIssue.id).label("issue_cnt"))
        .outerjoin(BookIssue, BookIssue.book_id == Book.id)
        .group_by(Book.id, Book.title, Book.available_copies, Book.total_copies)
        .order_by(func.count(BookIssue.id).desc(), Book.is_popular.desc())
        .limit(6)
        .all()
    )
    popular_books = [
        {
            "id": bid,
            "title": title,
            "available_copies": avail,
            "total_copies": total,
            "issue_count": int(cnt),
        }
        for bid, title, avail, total, cnt in pop_rows
    ]

    # Acquisition statistics
    acq_requests_pending = db.query(func.count(PurchaseRequest.id)).filter(PurchaseRequest.status == "requested").scalar() or 0
    acq_orders_active = db.query(func.count(PurchaseOrder.id)).filter(PurchaseOrder.status.in_(["ordered", "partially_received", "received"])).scalar() or 0
    acq_spend = float(db.query(func.coalesce(func.sum(PurchaseOrder.total_amount), 0)).scalar() or 0)

    return {
        "kpis": {
            "total_books": int(total_books),
            "total_copies": int(total_copies),
            "available_books": int(available_books),
            "issued_books": int(issued_books),
            "total_members": int(total_members),
            "active_members": int(active_members),
            "overdue_books": int(overdue_books),
            "pending_reservations": int(pending_reservations),
            "fine_collected": fine_collected,
            "fine_pending": fine_pending,
        },
        "monthly_circulation": list(months_map.values()),
        "category_distribution": category_distribution,
        "department_stats": department_stats,
        "popular_books": popular_books,
        "acquisition_stats": {
            "pending_requests": int(acq_requests_pending),
            "active_orders": int(acq_orders_active),
            "total_committed_spend": acq_spend,
        },
    }


def _collect_report_data(report_type: str, db: Session) -> tuple[str, list[str], list[list]]:
    if report_type == "inventory":
        rows = db.query(BookCopy).options(joinedload(BookCopy.book)).order_by(BookCopy.accession_number).all()
        headers = ["Accession No", "Barcode", "Book Title", "Rack", "Shelf", "Condition", "Availability"]
        data = [[c.accession_number, c.barcode, c.book.title if c.book else "-", c.rack_number or "-", c.shelf_number or "-", c.condition_status, c.availability_status] for c in rows]
        return "Book Inventory Report", headers, data

    if report_type == "circulation":
        rows = db.query(BookIssue).options(joinedload(BookIssue.book), joinedload(BookIssue.copy), joinedload(BookIssue.member)).order_by(BookIssue.issue_date.desc()).all()
        headers = ["Issue No", "Member", "Book Title", "Accession", "Issue Date", "Due Date", "Status"]
        data = [[i.issue_number, i.member.full_name if i.member else "-", i.book.title if i.book else "-", i.copy.accession_number if i.copy else "-", i.issue_date.strftime("%Y-%m-%d"), i.due_date.strftime("%Y-%m-%d"), i.status] for i in rows]
        return "Issue & Return Report", headers, data

    if report_type == "overdue":
        now = datetime.now()
        rows = db.query(BookIssue).options(joinedload(BookIssue.book), joinedload(BookIssue.member)).filter(BookIssue.status.in_(["issued", "overdue"]), BookIssue.due_date < now).all()
        headers = ["Issue No", "Member Code", "Member Name", "Book Title", "Due Date", "Days Overdue"]
        data = [[i.issue_number, i.member.member_code if i.member else "-", i.member.full_name if i.member else "-", i.book.title if i.book else "-", i.due_date.strftime("%Y-%m-%d"), (now.date() - i.due_date.date()).days] for i in rows]
        return "Overdue Books Report", headers, data

    if report_type == "fines":
        rows = db.query(Fine).options(joinedload(Fine.member)).order_by(Fine.created_at.desc()).all()
        headers = ["Fine No", "Member", "Type", "Amount", "Paid", "Waived", "Balance", "Status"]
        data = [[f.fine_number, f.member.full_name if f.member else "-", f.fine_type, float(f.amount), float(f.paid_amount), float(f.waived_amount), float(f.balance_amount), f.status] for f in rows]
        return "Fine Collection & Pending Report", headers, data

    if report_type == "membership":
        rows = db.query(Member).options(joinedload(Member.category), joinedload(Member.department)).order_by(Member.member_code).all()
        headers = ["Member Code", "Full Name", "Category", "Department", "Email", "Expiry Date", "Status"]
        data = [[m.member_code, m.full_name, m.category.name if m.category else "-", m.department.name if m.department else "-", m.email, str(m.expiry_date), m.status] for m in rows]
        return "Membership Directory Report", headers, data

    if report_type == "acquisition":
        rows = db.query(PurchaseOrder).options(joinedload(PurchaseOrder.supplier)).order_by(PurchaseOrder.order_date.desc()).all()
        headers = ["PO Number", "Supplier", "Order Date", "Budget Head", "Total Amount", "Status"]
        data = [[o.po_number, o.supplier.name if o.supplier else "-", str(o.order_date), o.budget_head or "-", float(o.total_amount), o.status] for o in rows]
        return "Acquisition & Procurement Report", headers, data

    if report_type == "lost_damaged":
        rows = db.query(BookCopy).options(joinedload(BookCopy.book)).filter(BookCopy.condition_status.in_(["damaged", "lost", "withdrawn"])).all()
        headers = ["Accession No", "Barcode", "Book Title", "Condition", "Availability", "Price"]
        data = [[c.accession_number, c.barcode, c.book.title if c.book else "-", c.condition_status, c.availability_status, float(c.purchase_price or 0)] for c in rows]
        return "Lost & Damaged Books Report", headers, data

    raise HTTPException(status_code=400, detail="Unsupported report type")


@router.get("/{report_type}")
def generate_report(
    report_type: str,
    export_format: str = Query(default="json", pattern=r"^(json|csv|excel|pdf)$"),
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    title, headers, rows = _collect_report_data(report_type, db)

    if export_format == "json":
        return {"title": title, "headers": headers, "rows": rows, "count": len(rows)}

    df = pd.DataFrame(rows, columns=headers)
    if export_format == "csv":
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        return Response(content=csv_bytes, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{report_type}_report.csv"'})

    if export_format == "excel":
        buf = BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name=report_type[:30])
        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{report_type}_report.xlsx"'},
        )

    pdf_bytes = build_table_pdf(title, f"Institutional Report ({len(rows)} records)", headers, rows)
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{report_type}_report.pdf"'})
