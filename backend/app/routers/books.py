from io import BytesIO
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
import pandas as pd
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.catalog import (
    Author,
    Book,
    BookAuthor,
    BookCopy,
    Category,
    Classification,
    Publisher,
    Subject,
)
from app.models.core import User
from app.schemas.catalog import BookCopyCreate, BookCopyUpdate, BookCreate, BookUpdate
from app.services.audit_service import log_audit
from app.services.barcode_service import generate_barcode_image, register_barcode_record
from app.utils.deps import STAFF_ROLES, require_roles
from app.utils.security import ALLOWED_IMAGE_EXTENSIONS, generate_code, save_validated_upload

router = APIRouter(tags=["Catalogue & OPAC"])


def _serialize_book(book: Book, include_copies: bool = False) -> dict:
    authors = [ba.author.name for ba in sorted(book.book_authors, key=lambda x: x.author_order) if ba.author]
    racks = sorted({f"{c.rack_number or '-'}/{c.shelf_number or '-'}" for c in book.copies if c.rack_number or c.shelf_number})
    data = {
        "id": book.id,
        "isbn13": book.isbn13,
        "isbn10": book.isbn10,
        "issn": book.issn,
        "title": book.title,
        "subtitle": book.subtitle,
        "edition": book.edition,
        "publication_year": book.publication_year,
        "language": book.language,
        "pages": book.pages,
        "price": float(book.price or 0),
        "publisher_id": book.publisher_id,
        "publisher_name": book.publisher.name if book.publisher else None,
        "category_id": book.category_id,
        "category_name": book.category.name if book.category else None,
        "subject_id": book.subject_id,
        "subject_name": book.subject.name if book.subject else None,
        "ddc_number": book.ddc_number,
        "udc_number": book.udc_number,
        "call_number": book.call_number,
        "cover_image_url": book.cover_image_url,
        "description": book.description,
        "marc21_json": book.marc21_json,
        "dublin_core_json": book.dublin_core_json,
        "material_type": book.material_type,
        "is_popular": book.is_popular,
        "is_reference_only": book.is_reference_only,
        "total_copies": book.total_copies,
        "available_copies": book.available_copies,
        "authors": authors,
        "locations": racks,
        "created_at": book.created_at,
    }
    if include_copies:
        data["copies"] = [
            {
                "id": c.id,
                "accession_number": c.accession_number,
                "barcode": c.barcode,
                "rfid_tag": c.rfid_tag,
                "branch_id": c.branch_id,
                "rack_number": c.rack_number,
                "shelf_number": c.shelf_number,
                "condition_status": c.condition_status,
                "availability_status": c.availability_status,
                "purchase_price": float(c.purchase_price or 0),
                "acquisition_source": c.acquisition_source,
                "acquired_date": c.acquired_date,
            }
            for c in book.copies
        ]
    return data


def _sync_book_counts(book: Book, db: Session) -> None:
    copies = db.query(BookCopy).filter(BookCopy.book_id == book.id).all()
    book.total_copies = sum(1 for c in copies if c.availability_status != "withdrawn")
    book.available_copies = sum(1 for c in copies if c.availability_status == "available")


def _build_metadata_standards(book: Book, author_names: list[str], publisher_name: Optional[str]) -> tuple[dict, dict]:
    marc = book.marc21_json or {
        "020": {"a": book.isbn13 or book.isbn10 or ""},
        "082": {"a": book.ddc_number or "", "2": "23"},
        "100": {"a": author_names[0] if author_names else ""},
        "245": {"a": book.title, "b": book.subtitle or ""},
        "250": {"a": book.edition or ""},
        "264": {"b": publisher_name or "", "c": str(book.publication_year or "")},
        "650": {"a": book.call_number or ""},
    }
    dc = book.dublin_core_json or {
        "title": book.title,
        "creator": ", ".join(author_names),
        "publisher": publisher_name or "",
        "date": str(book.publication_year or ""),
        "identifier": book.isbn13 or book.isbn10 or book.issn or "",
        "language": book.language,
        "type": book.material_type,
        "description": book.description or "",
    }
    return marc, dc


# ---------------- PUBLIC OPAC ENDPOINTS (NO LOGIN REQUIRED) ----------------

@router.get("/api/opac/highlights")
def opac_highlights(db: Session = Depends(get_db)):
    base_q = db.query(Book).options(
        joinedload(Book.publisher),
        joinedload(Book.category),
        joinedload(Book.subject),
        joinedload(Book.book_authors).joinedload(BookAuthor.author),
        joinedload(Book.copies),
    )
    new_arrivals = [_serialize_book(b) for b in base_q.order_by(Book.created_at.desc()).limit(8).all()]
    popular = [_serialize_book(b) for b in base_q.filter(Book.is_popular == True).order_by(Book.id.desc()).limit(8).all()]
    categories = db.query(Category).order_by(Category.name).all()
    subjects = db.query(Subject).order_by(Subject.name).all()
    total_titles = db.query(func.count(Book.id)).scalar() or 0
    total_copies = db.query(func.coalesce(func.sum(Book.total_copies), 0)).scalar() or 0
    available_copies = db.query(func.coalesce(func.sum(Book.available_copies), 0)).scalar() or 0
    return {
        "stats": {
            "total_titles": total_titles,
            "total_copies": int(total_copies),
            "available_copies": int(available_copies),
        },
        "new_arrivals": new_arrivals,
        "popular_books": popular,
        "categories": categories,
        "subjects": subjects,
    }


@router.get("/api/opac/search")
def opac_search(
    q: Optional[str] = None,
    title: Optional[str] = None,
    author: Optional[str] = None,
    isbn: Optional[str] = None,
    publisher: Optional[str] = None,
    subject_id: Optional[int] = None,
    category_id: Optional[int] = None,
    ddc: Optional[str] = None,
    material_type: Optional[str] = None,
    available_only: bool = False,
    sort_by: str = Query(default="recent", pattern=r"^(recent|title|year|popular)$"),
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
):
    query = db.query(Book).options(
        joinedload(Book.publisher),
        joinedload(Book.category),
        joinedload(Book.subject),
        joinedload(Book.book_authors).joinedload(BookAuthor.author),
        joinedload(Book.copies),
    )

    if q:
        like = f"%{q.strip()}%"
        query = query.outerjoin(Book.publisher).outerjoin(Book.book_authors).outerjoin(BookAuthor.author).filter(
            or_(
                Book.title.ilike(like),
                Book.subtitle.ilike(like),
                Book.isbn13.ilike(like),
                Book.isbn10.ilike(like),
                Book.issn.ilike(like),
                Book.call_number.ilike(like),
                Book.ddc_number.ilike(like),
                Publisher.name.ilike(like),
                Author.name.ilike(like),
            )
        )
    if title:
        query = query.filter(Book.title.ilike(f"%{title.strip()}%"))
    if isbn:
        clean = isbn.strip().replace("-", "")
        query = query.filter(or_(Book.isbn13.ilike(f"%{clean}%"), Book.isbn10.ilike(f"%{clean}%"), Book.issn.ilike(f"%{clean}%")))
    if author:
        query = query.join(Book.book_authors).join(BookAuthor.author).filter(Author.name.ilike(f"%{author.strip()}%"))
    if publisher:
        query = query.join(Book.publisher).filter(Publisher.name.ilike(f"%{publisher.strip()}%"))
    if subject_id:
        query = query.filter(Book.subject_id == subject_id)
    if category_id:
        query = query.filter(Book.category_id == category_id)
    if ddc:
        query = query.filter(Book.ddc_number.ilike(f"%{ddc.strip()}%"))
    if material_type:
        query = query.filter(Book.material_type == material_type)
    if available_only:
        query = query.filter(Book.available_copies > 0)

    if sort_by == "title":
        query = query.order_by(Book.title.asc())
    elif sort_by == "year":
        query = query.order_by(Book.publication_year.desc())
    elif sort_by == "popular":
        query = query.order_by(Book.is_popular.desc(), Book.id.desc())
    else:
        query = query.order_by(Book.created_at.desc())

    books = query.distinct().offset(offset).limit(limit).all()
    return {"count": len(books), "items": [_serialize_book(b, include_copies=False) for b in books]}


@router.get("/api/opac/books/{book_id}")
def opac_book_detail(book_id: int, db: Session = Depends(get_db)):
    book = (
        db.query(Book)
        .options(
            joinedload(Book.publisher),
            joinedload(Book.category),
            joinedload(Book.subject),
            joinedload(Book.book_authors).joinedload(BookAuthor.author),
            joinedload(Book.copies),
        )
        .filter(Book.id == book_id)
        .first()
    )
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    return _serialize_book(book, include_copies=True)


# ---------------- STAFF BOOK & CATALOGUING MANAGEMENT ----------------

@router.get("/api/books/duplicates/check")
def check_duplicate_book(
    isbn13: Optional[str] = None,
    title: Optional[str] = None,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    matches = []
    if isbn13:
        matches.extend(db.query(Book).filter(or_(Book.isbn13 == isbn13.strip(), Book.isbn10 == isbn13.strip())).all())
    if title and not matches:
        matches.extend(db.query(Book).filter(Book.title.ilike(f"%{title.strip()}%")).limit(5).all())
    return [{"id": b.id, "title": b.title, "isbn13": b.isbn13, "edition": b.edition} for b in matches]


@router.get("/api/books")
def list_books(
    q: Optional[str] = None,
    category_id: Optional[int] = None,
    limit: int = Query(default=100, le=500),
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    return opac_search(q=q, category_id=category_id, limit=limit, db=db)


@router.post("/api/books", status_code=201)
def create_book(
    payload: BookCreate,
    request: Request,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    if payload.isbn13 and db.query(Book).filter(Book.isbn13 == payload.isbn13.strip()).first():
        raise HTTPException(status_code=409, detail="A bibliographic record with this ISBN-13 already exists")

    pub_id = payload.publisher_id
    pub_name = payload.publisher_name
    if not pub_id and pub_name:
        pub = db.query(Publisher).filter(Publisher.name == pub_name.strip()).first()
        if not pub:
            pub = Publisher(name=pub_name.strip())
            db.add(pub)
            db.flush()
        pub_id = pub.id

    book = Book(
        isbn13=payload.isbn13.strip() if payload.isbn13 else None,
        isbn10=payload.isbn10.strip() if payload.isbn10 else None,
        issn=payload.issn.strip() if payload.issn else None,
        title=payload.title.strip(),
        subtitle=payload.subtitle,
        edition=payload.edition,
        publication_year=payload.publication_year,
        language=payload.language,
        pages=payload.pages,
        price=payload.price,
        publisher_id=pub_id,
        category_id=payload.category_id,
        subject_id=payload.subject_id,
        classification_id=payload.classification_id,
        ddc_number=payload.ddc_number,
        udc_number=payload.udc_number,
        call_number=payload.call_number or (f"{payload.ddc_number or '000'} {payload.title[:3].upper()}"),
        cover_image_url=payload.cover_image_url,
        description=payload.description,
        material_type=payload.material_type,
        is_popular=payload.is_popular,
        is_reference_only=payload.is_reference_only,
        library_id=1,
        created_by=user.id,
    )
    all_authors = payload.author_names + payload.co_author_names
    marc, dc = _build_metadata_standards(book, all_authors, pub_name)
    book.marc21_json = payload.marc21_json or marc
    book.dublin_core_json = payload.dublin_core_json or dc

    db.add(book)
    db.flush()

    order = 1
    for role_name, names in [("author", payload.author_names), ("co_author", payload.co_author_names)]:
        for name in names:
            clean = name.strip()
            if not clean:
                continue
            auth = db.query(Author).filter(Author.name == clean).first()
            if not auth:
                auth = Author(name=clean)
                db.add(auth)
                db.flush()
            db.add(BookAuthor(book_id=book.id, author_id=auth.id, role=role_name, author_order=order))
            order += 1

    for i in range(payload.initial_copies):
        acc = generate_code("ACC") + f"-{i+1}"
        bc = f"BK{book.id:05d}{i+1:03d}"
        copy = BookCopy(
            book_id=book.id,
            accession_number=acc,
            barcode=bc,
            branch_id=payload.branch_id or 1,
            rack_number=payload.rack_number,
            shelf_number=payload.shelf_number,
            purchase_price=payload.price,
            condition_status="good",
            availability_status="available",
        )
        db.add(copy)
        db.flush()
        img_path = generate_barcode_image(bc)
        register_barcode_record(db, bc, "barcode", "book_copy", copy.id, img_path, generated_by=user.id)

    _sync_book_counts(book, db)
    log_audit(db, action="BOOK_CREATED", module="catalog", user=user, entity_type="book", entity_id=book.id, details={"title": book.title}, request=request)
    db.commit()
    return opac_book_detail(book.id, db)


@router.put("/api/books/{book_id}")
def update_book(
    book_id: int,
    payload: BookUpdate,
    request: Request,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    for field in (
        "isbn13", "isbn10", "issn", "title", "subtitle", "edition", "publication_year",
        "language", "pages", "price", "category_id", "subject_id", "ddc_number",
        "udc_number", "call_number", "cover_image_url", "description", "material_type",
        "is_popular", "is_reference_only", "marc21_json", "dublin_core_json",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(book, field, val)

    if payload.publisher_name:
        pub = db.query(Publisher).filter(Publisher.name == payload.publisher_name.strip()).first()
        if not pub:
            pub = Publisher(name=payload.publisher_name.strip())
            db.add(pub)
            db.flush()
        book.publisher_id = pub.id

    if payload.author_names is not None:
        db.query(BookAuthor).filter(BookAuthor.book_id == book.id).delete()
        for idx, name in enumerate(payload.author_names, start=1):
            clean = name.strip()
            if not clean:
                continue
            auth = db.query(Author).filter(Author.name == clean).first()
            if not auth:
                auth = Author(name=clean)
                db.add(auth)
                db.flush()
            db.add(BookAuthor(book_id=book.id, author_id=auth.id, role="author", author_order=idx))

    log_audit(db, action="BOOK_UPDATED", module="catalog", user=user, entity_type="book", entity_id=book.id, request=request)
    db.commit()
    return opac_book_detail(book.id, db)


@router.put("/api/books/{book_id}/reference-only")
def toggle_book_reference_only(
    book_id: int,
    is_reference_only: bool,
    request: Request,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    book.is_reference_only = is_reference_only
    book.material_type = "reference" if is_reference_only else ("book" if book.material_type == "reference" else book.material_type)
    log_audit(db, action="BOOK_REFERENCE_ONLY_UPDATED", module="catalog", user=user, entity_type="book", entity_id=book_id, details={"is_reference_only": is_reference_only}, request=request)
    db.commit()
    return {"id": book.id, "title": book.title, "is_reference_only": book.is_reference_only}


@router.delete("/api/books/{book_id}")
def delete_book(
    book_id: int,
    request: Request,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    issued_count = db.query(BookCopy).filter(BookCopy.book_id == book_id, BookCopy.availability_status == "issued").count()
    if issued_count > 0:
        raise HTTPException(status_code=400, detail="Cannot delete book with currently issued copies")

    db.delete(book)
    log_audit(db, action="BOOK_DELETED", module="catalog", user=user, entity_type="book", entity_id=book_id, request=request)
    db.commit()
    return {"message": "Book deleted successfully"}


@router.post("/api/books/{book_id}/cover")
async def upload_book_cover(
    book_id: int,
    file: UploadFile = File(...),
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    rel_path, _, _ = await save_validated_upload(file, "covers", ALLOWED_IMAGE_EXTENSIONS, max_mb=5)
    book.cover_image_url = rel_path
    db.commit()
    return {"cover_image_url": rel_path}


@router.post("/api/books/{book_id}/copies", status_code=201)
def add_book_copy(
    book_id: int,
    payload: BookCopyCreate,
    request: Request,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    acc = payload.accession_number or generate_code("ACC")
    bc = payload.barcode or generate_code("BK").replace("-", "")
    if db.query(BookCopy).filter(or_(BookCopy.accession_number == acc, BookCopy.barcode == bc)).first():
        raise HTTPException(status_code=400, detail="Duplicate accession number or barcode")

    copy = BookCopy(
        book_id=book_id,
        accession_number=acc,
        barcode=bc,
        rfid_tag=payload.rfid_tag,
        branch_id=payload.branch_id,
        rack_number=payload.rack_number,
        shelf_number=payload.shelf_number,
        condition_status=payload.condition_status,
        availability_status=payload.availability_status,
        purchase_price=payload.purchase_price or book.price,
        acquisition_source=payload.acquisition_source,
        acquired_date=payload.acquired_date,
        notes=payload.notes,
    )
    db.add(copy)
    db.flush()
    img_path = generate_barcode_image(bc)
    register_barcode_record(db, bc, "barcode", "book_copy", copy.id, img_path, generated_by=user.id, rfid_uid=payload.rfid_tag)
    _sync_book_counts(book, db)
    log_audit(db, action="COPY_ADDED", module="catalog", user=user, entity_type="book_copy", entity_id=copy.id, request=request)
    db.commit()
    return {"id": copy.id, "accession_number": copy.accession_number, "barcode": copy.barcode, "barcode_image": img_path}


@router.put("/api/copies/{copy_id}")
def update_book_copy(
    copy_id: int,
    payload: BookCopyUpdate,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    copy = db.query(BookCopy).filter(BookCopy.id == copy_id).first()
    if not copy:
        raise HTTPException(status_code=404, detail="Book copy not found")
    for field in ("rack_number", "shelf_number", "rfid_tag", "condition_status", "availability_status", "branch_id", "notes"):
        val = getattr(payload, field)
        if val is not None:
            setattr(copy, field, val)
    _sync_book_counts(copy.book, db)
    db.commit()
    return {"id": copy.id, "availability_status": copy.availability_status, "condition_status": copy.condition_status}


# ---------------- TAXONOMY / AUTHORITY LOOKUPS ----------------

@router.get("/api/catalog/metadata")
def get_catalog_metadata(db: Session = Depends(get_db)):
    return {
        "authors": db.query(Author).order_by(Author.name).all(),
        "publishers": db.query(Publisher).order_by(Publisher.name).all(),
        "categories": db.query(Category).order_by(Category.name).all(),
        "subjects": db.query(Subject).order_by(Subject.name).all(),
        "classifications": db.query(Classification).order_by(Classification.scheme, Classification.code).all(),
    }


@router.post("/api/catalog/categories", status_code=201)
def create_category(name: str, code: str, description: Optional[str] = None, user: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    cat = Category(name=name.strip(), code=code.strip().upper(), description=description)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.post("/api/catalog/subjects", status_code=201)
def create_subject(name: str, code: Optional[str] = None, authority_source: str = "LCSH", user: User = Depends(require_roles(STAFF_ROLES)), db: Session = Depends(get_db)):
    subj = Subject(name=name.strip(), code=code, authority_source=authority_source)
    db.add(subj)
    db.commit()
    db.refresh(subj)
    return subj


# ---------------- BOOK BULK CSV/EXCEL IMPORT & SCANNING ----------------

@router.get("/api/books/import/template")
def download_books_import_template(user: User = Depends(require_roles(STAFF_ROLES))):
    csv_sample = (
        "title,subtitle,isbn13,authors,publisher,publication_year,edition,language,category,subject,ddc_number,call_number,price,copies,rack_number,shelf_number,description\n"
        "\"Computer Networks\",\"A Systems Approach\",9780128182000,\"Larry L. Peterson; Bruce S. Davie\",\"Morgan Kaufmann\",2021,\"6th Edition\",English,\"Computer Science\",\"Operating Systems & Networks\",004.6,\"004.6 PET\",1150.00,2,R-CS-04,S-01,\"Comprehensive networking textbook\"\n"
    )
    return Response(
        content=csv_sample.encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="books_import_template.csv"'},
    )


@router.post("/api/books/import")
async def bulk_import_books(
    file: UploadFile = File(...),
    request: Request = None,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    """Bulk import books and copies from CSV or Excel (.xlsx/.xls)."""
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
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {exc}")

    df.columns = [str(c).strip().lower() for c in df.columns]
    if "title" not in df.columns:
        raise HTTPException(status_code=400, detail="Import file must contain a 'title' column")

    imported_books = 0
    imported_copies = 0
    skipped = 0
    errors = []

    def _cell(row, key, default=None):
        v = row.get(key)
        if v is None or pd.isna(v):
            return default
        s = str(v).strip()
        return s if s and s.lower() != "nan" else default

    for idx, row in df.iterrows():
        title = _cell(row, "title")
        if not title:
            skipped += 1
            continue

        isbn13 = _cell(row, "isbn13")
        isbn10 = _cell(row, "isbn10")
        if isbn13 and db.query(Book).filter(Book.isbn13 == isbn13).first():
            skipped += 1
            continue

        try:
            pub_id = None
            pub_name = _cell(row, "publisher")
            if pub_name:
                pub = db.query(Publisher).filter(Publisher.name == pub_name).first()
                if not pub:
                    pub = Publisher(name=pub_name)
                    db.add(pub)
                    db.flush()
                pub_id = pub.id

            cat_id = None
            cat_name = _cell(row, "category")
            if cat_name:
                cat = db.query(Category).filter(or_(Category.name == cat_name, Category.code == cat_name.upper())).first()
                if not cat:
                    code_slug = "".join(ch for ch in cat_name.upper() if ch.isalnum())[:12] or f"CAT{idx+1}"
                    if db.query(Category).filter(Category.code == code_slug).first():
                        code_slug = f"{code_slug[:8]}{idx+1}"
                    cat = Category(name=cat_name, code=code_slug)
                    db.add(cat)
                    db.flush()
                cat_id = cat.id

            subj_id = None
            subj_name = _cell(row, "subject")
            if subj_name:
                subj = db.query(Subject).filter(Subject.name == subj_name).first()
                if not subj:
                    subj = Subject(name=subj_name)
                    db.add(subj)
                    db.flush()
                subj_id = subj.id

            year_val = _cell(row, "publication_year")
            pub_year = int(float(year_val)) if year_val else None
            price_val = _cell(row, "price", "0")
            price = float(price_val)
            copies_val = _cell(row, "copies", "1")
            num_copies = max(0, min(50, int(float(copies_val))))
            ddc = _cell(row, "ddc_number")
            call_no = _cell(row, "call_number") or f"{ddc or '000'} {title[:3].upper()}"
            authors_raw = _cell(row, "authors", "")
            author_list = [a.strip() for a in authors_raw.replace(";", ",").split(",") if a.strip()]
            ref_raw = (_cell(row, "is_reference_only", "false") or "false").lower()
            is_ref_only = ref_raw in ("true", "1", "yes", "y", "reading_only")

            book = Book(
                isbn13=isbn13,
                isbn10=isbn10,
                title=title[:300],
                subtitle=_cell(row, "subtitle"),
                edition=_cell(row, "edition"),
                publication_year=pub_year,
                language=_cell(row, "language", "English"),
                price=price,
                publisher_id=pub_id,
                category_id=cat_id,
                subject_id=subj_id,
                ddc_number=ddc,
                call_number=call_no,
                description=_cell(row, "description"),
                material_type="reference" if is_ref_only else "book",
                is_reference_only=is_ref_only,
                library_id=1,
                created_by=user.id,
            )
            marc, dc = _build_metadata_standards(book, author_list, pub_name)
            book.marc21_json = marc
            book.dublin_core_json = dc
            db.add(book)
            db.flush()

            for order_idx, aname in enumerate(author_list, start=1):
                auth = db.query(Author).filter(Author.name == aname).first()
                if not auth:
                    auth = Author(name=aname)
                    db.add(auth)
                    db.flush()
                db.add(BookAuthor(book_id=book.id, author_id=auth.id, role="author", author_order=order_idx))

            rack = _cell(row, "rack_number", "R-GEN-01")
            shelf = _cell(row, "shelf_number", "S-01")
            for c_idx in range(num_copies):
                acc = generate_code("ACC") + f"-{book.id}{c_idx+1}"
                bc = f"BK{book.id:05d}{c_idx+1:03d}"
                cp = BookCopy(
                    book_id=book.id,
                    accession_number=acc[:60],
                    barcode=bc[:64],
                    branch_id=1,
                    rack_number=rack,
                    shelf_number=shelf,
                    purchase_price=price,
                    acquisition_source="CSV/Excel Import",
                )
                db.add(cp)
                db.flush()
                img_path = generate_barcode_image(bc)
                register_barcode_record(db, bc, "barcode", "book_copy", cp.id, img_path, generated_by=user.id)
                imported_copies += 1

            _sync_book_counts(book, db)
            imported_books += 1
        except Exception as exc:
            errors.append(f"Row {idx + 2}: {exc}")

    log_audit(db, action="BOOKS_BULK_IMPORTED", module="catalog", user=user, details={"books": imported_books, "copies": imported_copies, "skipped": skipped}, request=request)
    db.commit()
    return {"imported_books": imported_books, "imported_copies": imported_copies, "skipped": skipped, "errors": errors}


@router.get("/api/books/scan/{code}")
def scan_book_by_code(
    code: str,
    user: User = Depends(require_roles(STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    """Scan a book copy barcode, accession number, RFID tag, or book ISBN-13 / ISBN-10."""
    clean = code.strip()
    copy = (
        db.query(BookCopy)
        .options(
            joinedload(BookCopy.book).joinedload(Book.publisher),
            joinedload(BookCopy.book).joinedload(Book.category),
            joinedload(BookCopy.book).joinedload(Book.book_authors).joinedload(BookAuthor.author),
            joinedload(BookCopy.book).joinedload(Book.copies),
        )
        .filter(or_(BookCopy.barcode == clean, BookCopy.accession_number == clean, BookCopy.rfid_tag == clean))
        .first()
    )
    if copy and copy.book:
        return {
            "match_type": "copy",
            "matched_copy": {
                "id": copy.id,
                "accession_number": copy.accession_number,
                "barcode": copy.barcode,
                "rfid_tag": copy.rfid_tag,
                "rack_number": copy.rack_number,
                "shelf_number": copy.shelf_number,
                "condition_status": copy.condition_status,
                "availability_status": copy.availability_status,
            },
            "book": _serialize_book(copy.book, include_copies=True),
        }

    book = (
        db.query(Book)
        .options(
            joinedload(Book.publisher),
            joinedload(Book.category),
            joinedload(Book.book_authors).joinedload(BookAuthor.author),
            joinedload(Book.copies),
        )
        .filter(or_(Book.isbn13 == clean, Book.isbn10 == clean, Book.issn == clean))
        .first()
    )
    if book:
        return {
            "match_type": "isbn",
            "matched_copy": None,
            "book": _serialize_book(book, include_copies=True),
        }

    raise HTTPException(status_code=404, detail=f"No book or copy matched scanned code '{clean}'")
