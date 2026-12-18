import io
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "sqlite:///./test_granthalaya.db")
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["RATE_LIMIT_REQUESTS"] = "2000"

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.circulation import BookIssue  # noqa: E402
from app.services.seed_service import ensure_seed_data  # noqa: E402


connect_args = {"check_same_thread": False} if TEST_DB_URL.startswith("sqlite") else {}
test_engine = create_engine(TEST_DB_URL, connect_args=connect_args)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        ensure_seed_data(db)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()
    if TEST_DB_URL.startswith("sqlite:///"):
        db_file = Path(TEST_DB_URL.replace("sqlite:///", ""))
        if db_file.exists():
            try:
                db_file.unlink()
            except PermissionError:
                pass


client = TestClient(app)


def login_as(username: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"username_or_email": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_01_authentication_and_roles():
    # Verify all 7 demo roles can sign in
    creds = [
        ("superadmin", "Admin@123", "super_admin"),
        ("libadmin", "LibAdmin@123", "library_admin"),
        ("librarian", "Librarian@123", "librarian"),
        ("assistant", "Assist@123", "assistant_librarian"),
        ("faculty1", "Faculty@123", "faculty"),
        ("student1", "Student@123", "student"),
        ("guest1", "Guest@123", "guest"),
    ]
    for uname, pwd, expected_role in creds:
        res = login_as(uname, pwd)
        assert res["user"]["role_code"] == expected_role
        assert res["access_token"]

    # Student must be forbidden from admin & staff book creation
    stu_tok = login_as("student1", "Student@123")["access_token"]
    r_forbidden = client.get("/api/admin/users", headers=auth_headers(stu_tok))
    assert r_forbidden.status_code == 403

    r_book_forbid = client.post("/api/books", json={"title": "Blocked"}, headers=auth_headers(stu_tok))
    assert r_book_forbid.status_code == 403

    # Self-registration + admin approval + forgot/reset password
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "newstudent99",
            "email": "newstudent99@nidgt.ac.in",
            "password": "Password@99",
            "full_name": "New Student 99",
            "role_code": "student",
        },
    )
    assert reg.status_code == 200
    uid = reg.json()["user_id"]

    # Blocked before approval
    assert client.post("/api/auth/login", json={"username_or_email": "newstudent99", "password": "Password@99"}).status_code == 403

    admin_tok = login_as("superadmin", "Admin@123")["access_token"]
    assert client.put(f"/api/admin/users/{uid}/approve?approve=true", headers=auth_headers(admin_tok)).status_code == 200
    assert client.post("/api/auth/login", json={"username_or_email": "newstudent99", "password": "Password@99"}).status_code == 200

    # Forgot & Reset password
    fp = client.post("/api/auth/forgot-password", json={"email": "newstudent99@nidgt.ac.in"})
    assert fp.status_code == 200
    reset_tok = fp.json()["dev_reset_token"]
    rp = client.post("/api/auth/reset-password", json={"token": reset_tok, "new_password": "NewPassword@99"})
    assert rp.status_code == 200
    assert client.post("/api/auth/login", json={"username_or_email": "newstudent99", "password": "NewPassword@99"}).status_code == 200


def test_02_opac_public_search_and_book_crud():
    # Public OPAC works without Authorization header
    hl = client.get("/api/opac/highlights")
    assert hl.status_code == 200
    assert hl.json()["stats"]["total_titles"] >= 4

    search = client.get("/api/opac/search?q=Algorithms")
    assert search.status_code == 200
    assert search.json()["count"] >= 1

    # Librarian creates book + copies + duplicate check
    lib_tok = login_as("librarian", "Librarian@123")["access_token"]
    create_res = client.post(
        "/api/books",
        headers=auth_headers(lib_tok),
        json={
            "isbn13": "9780134685991",
            "title": "Effective Java",
            "subtitle": "Best Practices for the Java Platform",
            "edition": "3rd Edition",
            "publication_year": 2018,
            "author_names": ["Joshua Bloch"],
            "publisher_name": "Addison-Wesley",
            "ddc_number": "005.133",
            "call_number": "005.133 BLO",
            "price": 950.00,
            "initial_copies": 2,
            "rack_number": "R-JAVA-01",
            "shelf_number": "S-02",
        },
    )
    assert create_res.status_code == 201, create_res.text
    book = create_res.json()
    assert book["total_copies"] == 2
    assert book["available_copies"] == 2
    assert "245" in book["marc21_json"]

    dups = client.get("/api/books/duplicates/check?isbn13=9780134685991", headers=auth_headers(lib_tok))
    assert dups.status_code == 200 and len(dups.json()) == 1

    # Book CSV template + bulk CSV import + barcode/ISBN scan
    tpl = client.get("/api/books/import/template", headers=auth_headers(lib_tok))
    assert tpl.status_code == 200

    books_csv = (
        "title,isbn13,authors,publisher,publication_year,category,ddc_number,price,copies,rack_number,shelf_number\n"
        "\"Refactoring\",\"9780134757599\",\"Martin Fowler\",\"Addison-Wesley\",2018,\"Computer Science\",\"005.1\",1100,2,R-CS-09,S-01\n"
    )
    b_imp = client.post(
        "/api/books/import",
        headers=auth_headers(lib_tok),
        files={"file": ("books.csv", io.BytesIO(books_csv.encode("utf-8")), "text/csv")},
    )
    assert b_imp.status_code == 200, b_imp.text
    assert b_imp.json()["imported_books"] == 1
    assert b_imp.json()["imported_copies"] == 2

    scan_isbn = client.get("/api/books/scan/9780134757599", headers=auth_headers(lib_tok))
    assert scan_isbn.status_code == 200
    assert scan_isbn.json()["match_type"] == "isbn"
    first_bc = scan_isbn.json()["book"]["copies"][0]["barcode"]

    scan_bc = client.get(f"/api/books/scan/{first_bc}", headers=auth_headers(lib_tok))
    assert scan_bc.status_code == 200
    assert scan_bc.json()["match_type"] == "copy"


def test_03_membership_crud_cards_and_bulk_import():
    lib_tok = login_as("librarian", "Librarian@123")["access_token"]
    mem_res = client.post(
        "/api/members",
        headers=auth_headers(lib_tok),
        json={
            "category_id": 1,
            "full_name": "Riya Deshpande",
            "email": "riya.deshpande@nidgt.ac.in",
            "enrollment_number": "2026CS091",
            "course": "B.Tech CSE",
            "create_user_account": True,
        },
    )
    assert mem_res.status_code == 201, mem_res.text
    m = mem_res.json()

    card = client.get(f"/api/members/{m['id']}/card", headers=auth_headers(lib_tok))
    assert card.status_code == 200
    assert card.json()["qr_code_url"].startswith("/uploads/qrcodes/")

    pdf_card = client.get(f"/api/members/{m['id']}/card/pdf", headers=auth_headers(lib_tok))
    assert pdf_card.status_code == 200 and pdf_card.headers["content-type"] == "application/pdf"

    # Bulk CSV import
    csv_data = "full_name,email,enrollment_number,course,category_code\nKabir Mehta,kabir@nidgt.ac.in,2026ECE01,B.Tech ECE,UG_STUDENT\n"
    imp = client.post(
        "/api/members/import",
        headers=auth_headers(lib_tok),
        files={"file": ("members.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["imported"] == 1

    # Separate Student & Faculty group filters + templates + Faculty override CSV import
    assert client.get("/api/members/import/template?member_type=student", headers=auth_headers(lib_tok)).status_code == 200
    assert client.get("/api/members/import/template?member_type=faculty", headers=auth_headers(lib_tok)).status_code == 200

    fac_csv = "full_name,email,enrollment_number,course,designation\nDr. Alok Verma,alok.verma@nidgt.ac.in,FAC-901,Mathematics,Professor\n"
    fac_imp = client.post(
        "/api/members/import",
        headers=auth_headers(lib_tok),
        data={"default_category_code": "FACULTY", "override_category": "true"},
        files={"file": ("faculty.csv", io.BytesIO(fac_csv.encode("utf-8")), "text/csv")},
    )
    assert fac_imp.status_code == 200 and fac_imp.json()["imported"] == 1
    assert fac_imp.json()["category_used"] == "FACULTY"

    stu_list = client.get("/api/members?member_group=student", headers=auth_headers(lib_tok)).json()
    fac_list = client.get("/api/members?member_group=faculty", headers=auth_headers(lib_tok)).json()
    assert all(m["category_code"] in ("UG_STUDENT", "PG_STUDENT") for m in stu_list)
    assert all(m["category_code"] == "FACULTY" for m in fac_list)
    assert len(stu_list) >= 1 and len(fac_list) >= 2


def test_04_circulation_fines_renewals_and_reservations():
    lib_tok = login_as("librarian", "Librarian@123")["access_token"]
    stu_tok = login_as("student1", "Student@123")["access_token"]

    # Issue Clean Code copy BK00000201 to MEM-STU-0001
    iss = client.post(
        "/api/circulation/issue",
        headers=auth_headers(lib_tok),
        json={"member_identifier": "MEM-STU-0001", "copy_identifier": "BK00000201"},
    )
    assert iss.status_code == 201, iss.text
    issue_id = iss.json()["id"]

    # Student self-renews
    ren = client.post("/api/circulation/renew", headers=auth_headers(stu_tok), json={"issue_id": issue_id})
    assert ren.status_code == 200
    assert ren.json()["renewal_count"] == 1

    # PDF Receipt
    rec_pdf = client.get(f"/api/circulation/issues/{issue_id}/receipt/pdf", headers=auth_headers(stu_tok))
    assert rec_pdf.status_code == 200 and rec_pdf.headers["content-type"] == "application/pdf"

    # Force overdue by 5 days to verify automatic fine calculation on return
    db = TestingSessionLocal()
    try:
        obj = db.query(BookIssue).filter(BookIssue.id == issue_id).first()
        obj.due_date = datetime.now() - timedelta(days=5)
        db.commit()
    finally:
        db.close()

    # Student checks live fine timeline while overdue
    tl = client.get("/api/circulation/my-fine-timeline", headers=auth_headers(stu_tok))
    assert tl.status_code == 200
    tl_data = tl.json()
    assert tl_data["summary"]["overdue_loans"] >= 1
    assert tl_data["summary"]["accrued_live_fine"] >= 10.0
    assert any(t["fine_started"] and t["days_overdue"] == 5 for t in tl_data["timelines"])

    # Staff checks overdue list for WhatsApp alerts
    ov = client.get("/api/circulation/overdue", headers=auth_headers(lib_tok))
    assert ov.status_code == 200
    assert any(o["days_overdue"] == 5 and o["estimated_fine"] == 10.0 and o["member_phone"] for o in ov.json())

    # Reserve Clean Code (book_id=2) by faculty1 before return so queue promotion is tested
    fac_tok = login_as("faculty1", "Faculty@123")["access_token"]
    res = client.post("/api/circulation/reservations", headers=auth_headers(fac_tok), json={"book_id": 2})
    assert res.status_code == 201

    ret = client.post(
        "/api/circulation/return",
        headers=auth_headers(lib_tok),
        json={"issue_or_copy_identifier": "BK00000201", "condition_on_return": "good"},
    )
    assert ret.status_code == 200, ret.text
    ret_data = ret.json()
    assert ret_data["days_overdue"] == 5
    assert ret_data["total_fine"] == 10.0  # 5 * 2.00
    assert ret_data["copy_status"] == "reserved"  # Promoted to waiting reservation!

    # Pay fine & test waiver on seeded fine
    fines = client.get("/api/fines", headers=auth_headers(lib_tok)).json()
    target_fine = next(f for f in fines if f["fine_number"] == ret_data["fine_number"])
    assert "member_phone" in target_fine and target_fine["member_phone"]
    pay = client.post(
        f"/api/fines/{target_fine['id']}/pay",
        headers=auth_headers(lib_tok),
        json={"amount": 10.0, "payment_method": "upi", "transaction_ref": "UPI12345"},
    )
    assert pay.status_code == 200
    assert pay.json()["fine_status"] == "paid"
    pay_pdf = client.get(f"/api/fines/payments/{pay.json()['payment_id']}/receipt/pdf", headers=auth_headers(lib_tok))
    assert pay_pdf.status_code == 200


def test_05_acquisitions_serials_digital_inventory_and_reports():
    fac_tok = login_as("faculty1", "Faculty@123")["access_token"]
    lib_tok = login_as("librarian", "Librarian@123")["access_token"]

    # Acquisition workflow: REQUEST -> APPROVAL -> PO -> RECEIVING -> ACCESSIONING
    pr = client.post(
        "/api/acquisitions/requests",
        headers=auth_headers(fac_tok),
        json={"title": "Operating System Concepts", "author_names": "Silberschatz", "isbn": "9781119800361", "quantity": 2, "estimated_price": 1100},
    )
    assert pr.status_code == 201
    pr_id = pr.json()["id"]

    dec = client.post(f"/api/acquisitions/requests/{pr_id}/decision", headers=auth_headers(lib_tok), json={"approve": True})
    assert dec.status_code == 200 and dec.json()["status"] == "approved"

    po = client.post(
        "/api/acquisitions/orders",
        headers=auth_headers(lib_tok),
        json={
            "request_id": pr_id,
            "supplier_id": 1,
            "items": [{"title": "Operating System Concepts", "author_names": "Silberschatz", "isbn": "9781119800361", "quantity": 2, "unit_price": 1050}],
        },
    )
    assert po.status_code == 201
    po_id = po.json()["id"]
    assert client.post(f"/api/acquisitions/orders/{po_id}/receive", headers=auth_headers(lib_tok)).status_code == 200
    acc = client.post(f"/api/acquisitions/orders/{po_id}/accession", headers=auth_headers(lib_tok))
    assert acc.status_code == 200 and len(acc.json()["accessioned_copies"]) == 2

    # Serials
    ser = client.post("/api/serials", headers=auth_headers(lib_tok), json={"title": "Nature Computing", "issn": "1234-5678", "serial_type": "journal", "frequency": "monthly"})
    assert ser.status_code == 201

    # Digital resource upload
    dig = client.post(
        "/api/digital",
        headers=auth_headers(lib_tok),
        data={"title": "Library Policy Handbook", "resource_type": "pdf", "license_type": "open_access", "allow_download": "true"},
        files={"file": ("policy.pdf", io.BytesIO(b"%PDF-1.4\n%test\n"), "application/pdf")},
    )
    assert dig.status_code == 201
    assert client.get(f"/api/digital/{dig.json()['id']}/download").status_code == 200

    # Inventory verification & barcode scan
    scan = client.get("/api/inventory/barcode/scan/BK00000102", headers=auth_headers(lib_tok))
    assert scan.status_code == 200 and scan.json()["entity_type"] == "book_copy"

    ver = client.post("/api/inventory/verifications", headers=auth_headers(lib_tok), json={"title": "Test Wing Audit"})
    assert ver.status_code == 201
    vid = ver.json()["id"]
    assert client.post(f"/api/inventory/verifications/{vid}/scan", headers=auth_headers(lib_tok), json={"barcode_or_accession": "BK00000102", "found_status": "found"}).status_code == 200
    assert client.post(f"/api/inventory/verifications/{vid}/reconcile", headers=auth_headers(lib_tok)).status_code == 200

    # Analytics & PDF/Excel/CSV Reports
    dash = client.get("/api/reports/dashboard", headers=auth_headers(lib_tok))
    assert dash.status_code == 200
    assert dash.json()["kpis"]["total_books"] >= 5

    for fmt in ("json", "csv", "excel", "pdf"):
        rep = client.get(f"/api/reports/inventory?export_format={fmt}", headers=auth_headers(lib_tok))
        assert rep.status_code == 200


def test_06_frontend_pages_waivers_lost_and_audit():
    assert client.get("/api/health").status_code == 200
    assert client.head("/api/health").status_code == 200

    # Verify all frontend pages & static assets serve HTTP 200
    for path in (
        "/",
        "/index.html",
        "/opac.html",
        "/login.html",
        "/admin/index.html",
        "/librarian/index.html",
        "/student/index.html",
        "/faculty/index.html",
        "/css/styles.css",
        "/js/api.js",
        "/js/ui.js",
        "/js/opac.js",
        "/js/portal-staff.js",
        "/js/portal-member.js",
        "/assets/granthika-logo.jpg",
    ):
        res = client.get(path)
        assert res.status_code == 200, f"Failed serving {path}"
    assert "login-3d-card" in client.get("/").text

    # Verify fine waiver & audit logs as Library Admin
    adm_tok = login_as("libadmin", "LibAdmin@123")["access_token"]
    fines = client.get("/api/fines", headers=auth_headers(adm_tok)).json()
    unpaid = next(f for f in fines if f["status"] == "unpaid")
    waive = client.post(
        f"/api/fines/{unpaid['id']}/waive",
        headers=auth_headers(adm_tok),
        json={"waiver_reason": "Verified library committee waiver"},
    )
    assert waive.status_code == 200
    assert waive.json()["status"] == "waived"

    audit = client.get("/api/admin/audit-logs", headers=auth_headers(adm_tok))
    assert audit.status_code == 200
    assert len(audit.json()) >= 3


def test_07_non_issuable_reading_only_and_student_book_donations():
    lib_tok = login_as("librarian", "Librarian@123")["access_token"]
    stu_tok = login_as("student1", "Student@123")["access_token"]

    # Create a Reading-Room Only (non-issuable) book
    ref_book = client.post(
        "/api/books",
        headers=auth_headers(lib_tok),
        json={
            "isbn13": "9780000000999",
            "title": "Rare Archival Encyclopedia",
            "author_names": ["Editorial Board"],
            "is_reference_only": True,
            "material_type": "reference",
            "initial_copies": 1,
            "rack_number": "R-REF-09",
            "shelf_number": "S-01",
        },
    )
    assert ref_book.status_code == 201
    bc = ref_book.json()["copies"][0]["barcode"]

    # Copy lookup marks it non-issuable, and issue endpoint rejects checkout
    cl = client.get(f"/api/circulation/copy-lookup/{bc}", headers=auth_headers(lib_tok))
    assert cl.status_code == 200
    assert cl.json()["is_reference_only"] is True
    assert cl.json()["issuable"] is False

    ml = client.get("/api/circulation/member-lookup/MEM-STU-0001", headers=auth_headers(lib_tok))
    assert ml.status_code == 200 and "active_loans" in ml.json()

    blocked_issue = client.post(
        "/api/circulation/issue",
        headers=auth_headers(lib_tok),
        json={"member_identifier": "MEM-STU-0001", "copy_identifier": bc},
    )
    assert blocked_issue.status_code == 400
    assert "Reference-only" in blocked_issue.json()["detail"]

    # Toggle reference-only status
    tog = client.put(f"/api/books/{ref_book.json()['id']}/reference-only?is_reference_only=false", headers=auth_headers(lib_tok))
    assert tog.status_code == 200 and tog.json()["is_reference_only"] is False

    # Student submits a book donation -> Librarian accepts & auto-accessions it
    don = client.post(
        "/api/donations",
        headers=auth_headers(stu_tok),
        json={
            "title": "Python Crash Course",
            "author_names": "Eric Matthes",
            "isbn": "9781718502703",
            "publisher_name": "No Starch Press",
            "publication_year": 2023,
            "book_condition": "good",
            "quantity": 2,
            "notes": "Clean copy for student library",
        },
    )
    assert don.status_code == 201, don.text
    don_id = don.json()["id"]

    my_dons = client.get("/api/donations", headers=auth_headers(stu_tok))
    assert my_dons.status_code == 200 and len(my_dons.json()) == 1

    acc = client.post(
        f"/api/donations/{don_id}/decision",
        headers=auth_headers(lib_tok),
        json={"approve": True, "rack_number": "R-DON-01", "shelf_number": "S-02"},
    )
    assert acc.status_code == 200, acc.text
    assert acc.json()["status"] == "approved"
    assert len(acc.json()["accessioned_copies"]) == 2


