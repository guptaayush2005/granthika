from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.catalog import Author, Book, BookAuthor, BookCopy
from app.models.core import User
from app.models.operations import (
    Invoice,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseRequest,
    Supplier,
)
from app.schemas.operations import (
    InvoiceCreate,
    PurchaseApprovalRequest,
    PurchaseOrderCreate,
    PurchaseRequestCreate,
    SupplierCreate,
)
from app.services.audit_service import log_audit
from app.services.barcode_service import generate_barcode_image, register_barcode_record
from app.services.notification_service import create_notification
from app.utils.deps import ADMIN_ROLES, STAFF_ROLES, get_current_user, require_roles
from app.utils.security import generate_code

router = APIRouter(prefix="/api/acquisitions", tags=["Acquisition & Procurement"])


@router.get("/suppliers")
def list_suppliers(user: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    return db.query(Supplier).order_by(Supplier.name).all()


@router.post("/suppliers", status_code=201)
def create_supplier(
    payload: SupplierCreate,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    code = payload.code or generate_code("SUP")
    sup = Supplier(
        code=code,
        name=payload.name.strip(),
        contact_person=payload.contact_person,
        email=payload.email,
        phone=payload.phone,
        address=payload.address,
        gst_number=payload.gst_number,
        bank_details=payload.bank_details,
        rating=payload.rating,
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)
    return sup


@router.get("/requests")
def list_purchase_requests(
    status: Optional[str] = None,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(PurchaseRequest)
    if current.role.code not in STAFF_ROLES:
        q = q.filter(PurchaseRequest.requested_by == current.id)
    if status:
        q = q.filter(PurchaseRequest.status == status)
    return q.order_by(PurchaseRequest.created_at.desc()).all()


@router.post("/requests", status_code=201)
def create_purchase_request(
    payload: PurchaseRequestCreate,
    request: Request,
    current: User = Depends(require_roles(("super_admin", "library_admin", "librarian", "assistant_librarian", "faculty"))),
    db: Session = Depends(get_db),
):
    pr = PurchaseRequest(
        request_number=generate_code("PR"),
        requested_by=current.id,
        department_id=payload.department_id or current.department_id,
        title=payload.title.strip(),
        author_names=payload.author_names,
        isbn=payload.isbn,
        publisher_name=payload.publisher_name,
        publication_year=payload.publication_year,
        edition=payload.edition,
        quantity=payload.quantity,
        estimated_price=payload.estimated_price,
        justification=payload.justification,
        status="requested",
    )
    db.add(pr)
    log_audit(db, action="PURCHASE_REQUESTED", module="acquisition", user=current, entity_type="purchase_request", entity_id=pr.request_number, request=request)
    db.commit()
    db.refresh(pr)
    return pr


@router.post("/requests/{req_id}/decision")
def decide_purchase_request(
    req_id: int,
    payload: PurchaseApprovalRequest,
    request: Request,
    approver: User = Depends(require_roles(("super_admin", "library_admin", "librarian"))),
    db: Session = Depends(get_db),
):
    pr = db.query(PurchaseRequest).filter(PurchaseRequest.id == req_id).first()
    if not pr:
        raise HTTPException(status_code=404, detail="Purchase request not found")

    if payload.approve:
        pr.status = "approved"
        pr.approved_by = approver.id
        pr.approved_at = datetime.now()
    else:
        pr.status = "rejected"
        pr.approved_by = approver.id
        pr.rejection_reason = payload.rejection_reason or "Rejected by committee"

    req_user = db.query(User).filter(User.id == pr.requested_by).first()
    if req_user:
        create_notification(
            db,
            notification_type="purchase_approval",
            title=f"Purchase Request {pr.status.upper()}: {pr.title}",
            message=f"Your book recommendation ({pr.request_number}) has been {pr.status}.",
            user_id=req_user.id,
            email_to=req_user.email,
        )
    log_audit(db, action=f"PURCHASE_REQUEST_{pr.status.upper()}", module="acquisition", user=approver, entity_type="purchase_request", entity_id=pr.request_number, request=request)
    db.commit()
    return {"id": pr.id, "request_number": pr.request_number, "status": pr.status}


@router.get("/orders")
def list_purchase_orders(user: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    orders = db.query(PurchaseOrder).options(joinedload(PurchaseOrder.items), joinedload(PurchaseOrder.supplier)).order_by(PurchaseOrder.created_at.desc()).all()
    return [
        {
            "id": o.id,
            "po_number": o.po_number,
            "request_id": o.request_id,
            "supplier_id": o.supplier_id,
            "supplier_name": o.supplier.name if o.supplier else None,
            "order_date": o.order_date,
            "expected_delivery_date": o.expected_delivery_date,
            "quotation_ref": o.quotation_ref,
            "total_amount": float(o.total_amount),
            "budget_head": o.budget_head,
            "status": o.status,
            "items": [
                {
                    "id": i.id,
                    "title": i.title,
                    "author_names": i.author_names,
                    "isbn": i.isbn,
                    "quantity": i.quantity,
                    "received_quantity": i.received_quantity,
                    "unit_price": float(i.unit_price),
                    "total_price": float(i.total_price),
                    "status": i.status,
                }
                for i in o.items
            ],
        }
        for o in orders
    ]


@router.post("/orders", status_code=201)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    request: Request,
    staff: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    sup = db.query(Supplier).filter(Supplier.id == payload.supplier_id).first()
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")

    total = sum((item.unit_price * item.quantity for item in payload.items), Decimal("0.00"))
    po = PurchaseOrder(
        po_number=generate_code("PO"),
        request_id=payload.request_id,
        supplier_id=sup.id,
        library_id=1,
        created_by=staff.id,
        order_date=date.today(),
        expected_delivery_date=payload.expected_delivery_date,
        quotation_ref=payload.quotation_ref,
        quotation_amount=payload.quotation_amount or total,
        total_amount=total,
        budget_head=payload.budget_head,
        status="ordered",
        notes=payload.notes,
    )
    db.add(po)
    db.flush()

    for item in payload.items:
        db.add(
            PurchaseOrderItem(
                po_id=po.id,
                title=item.title.strip(),
                author_names=item.author_names,
                isbn=item.isbn,
                quantity=item.quantity,
                unit_price=item.unit_price,
                total_price=item.unit_price * item.quantity,
                status="pending",
            )
        )

    if payload.request_id:
        pr = db.query(PurchaseRequest).filter(PurchaseRequest.id == payload.request_id).first()
        if pr:
            pr.status = "ordered"

    log_audit(db, action="PO_CREATED", module="acquisition", user=staff, entity_type="purchase_order", entity_id=po.po_number, request=request)
    db.commit()
    return {"id": po.id, "po_number": po.po_number, "total_amount": float(po.total_amount), "status": po.status}


@router.post("/orders/{po_id}/receive")
def receive_purchase_order(po_id: int, request: Request, staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    po = db.query(PurchaseOrder).options(joinedload(PurchaseOrder.items)).filter(PurchaseOrder.id == po_id).first()
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    for item in po.items:
        item.received_quantity = item.quantity
        if item.status == "pending":
            item.status = "received"
    po.status = "received"
    if po.request_id:
        pr = db.query(PurchaseRequest).filter(PurchaseRequest.id == po.request_id).first()
        if pr:
            pr.status = "received"
    log_audit(db, action="PO_RECEIVED", module="acquisition", user=staff, entity_type="purchase_order", entity_id=po.po_number, request=request)
    db.commit()
    return {"po_number": po.po_number, "status": po.status}


@router.post("/orders/{po_id}/accession")
def accession_purchase_order(po_id: int, request: Request, staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    """Convert received PO items into Book records and accessioned BookCopies."""
    po = db.query(PurchaseOrder).options(joinedload(PurchaseOrder.items)).filter(PurchaseOrder.id == po_id).first()
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status not in ("received", "ordered"):
        raise HTTPException(status_code=400, detail=f"PO in status '{po.status}' cannot be accessioned")

    created_copies = []
    for item in po.items:
        if item.status == "accessioned":
            continue
        book = None
        if item.isbn:
            book = db.query(Book).filter(Book.isbn13 == item.isbn.strip()).first()
        if not book:
            book = Book(
                isbn13=item.isbn.strip() if item.isbn else None,
                title=item.title,
                price=item.unit_price,
                library_id=1,
                created_by=staff.id,
            )
            db.add(book)
            db.flush()
            if item.author_names:
                for idx, name in enumerate(item.author_names.split(","), start=1):
                    clean = name.strip()
                    if not clean:
                        continue
                    auth = db.query(Author).filter(Author.name == clean).first()
                    if not auth:
                        auth = Author(name=clean)
                        db.add(auth)
                        db.flush()
                    db.add(BookAuthor(book_id=book.id, author_id=auth.id, role="author", author_order=idx))

        qty = item.received_quantity or item.quantity
        for i in range(qty):
            acc = generate_code("ACC") + f"-{item.id}{i+1}"
            bc = generate_code("BK").replace("-", "") + f"{i+1}"
            cp = BookCopy(
                book_id=book.id,
                accession_number=acc[:60],
                barcode=bc[:64],
                branch_id=1,
                rack_number="R-NEW-01",
                shelf_number="S-01",
                purchase_price=item.unit_price,
                acquisition_source=f"PO:{po.po_number}",
                acquired_date=date.today(),
            )
            db.add(cp)
            db.flush()
            img = generate_barcode_image(cp.barcode)
            register_barcode_record(db, cp.barcode, "barcode", "book_copy", cp.id, img, generated_by=staff.id)
            created_copies.append(cp.accession_number)

        book.total_copies = db.query(BookCopy).filter(BookCopy.book_id == book.id).count()
        book.available_copies = db.query(BookCopy).filter(BookCopy.book_id == book.id, BookCopy.availability_status == "available").count()
        item.book_id = book.id
        item.received_quantity = qty
        item.status = "accessioned"

    po.status = "accessioned"
    if po.request_id:
        pr = db.query(PurchaseRequest).filter(PurchaseRequest.id == po.request_id).first()
        if pr:
            pr.status = "accessioned"
    log_audit(db, action="PO_ACCESSIONED", module="acquisition", user=staff, entity_type="purchase_order", entity_id=po.po_number, details={"copies": created_copies}, request=request)
    db.commit()
    return {"po_number": po.po_number, "status": po.status, "accessioned_copies": created_copies}


@router.get("/invoices")
def list_invoices(user: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    return db.query(Invoice).order_by(Invoice.invoice_date.desc()).all()


@router.post("/invoices", status_code=201)
def create_invoice(payload: InvoiceCreate, staff: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    po = db.query(PurchaseOrder).filter(PurchaseOrder.id == payload.po_id).first()
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    total = payload.subtotal + payload.tax_amount - payload.discount_amount
    inv = Invoice(
        invoice_number=payload.invoice_number.strip(),
        po_id=po.id,
        supplier_id=po.supplier_id,
        invoice_date=payload.invoice_date,
        due_date=payload.due_date,
        subtotal=payload.subtotal,
        tax_amount=payload.tax_amount,
        discount_amount=payload.discount_amount,
        total_amount=total,
        notes=payload.notes,
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return inv


@router.post("/invoices/{invoice_id}/pay")
def mark_invoice_paid(invoice_id: int, admin: User = Depends(require_roles(ADMIN_ROLES)), db: Session = Depends(get_db)):
    inv = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    inv.payment_status = "paid"
    inv.paid_at = datetime.now()
    db.commit()
    return {"invoice_number": inv.invoice_number, "payment_status": inv.payment_status}
