from datetime import date, datetime, timedelta
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models.core import (
    Branch,
    Department,
    Library,
    LibrarySetting,
    Permission,
    Role,
    RolePermission,
    User,
)
from app.models.membership import Member, MembershipCategory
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
from app.models.circulation import BookIssue, BookReturn, Fine, FinePayment, Renewal, Reservation
from app.models.operations import (
    BarcodeRecord,
    BookDonation,
    DigitalResource,
    InventoryVerification,
    InventoryVerificationItem,
    Invoice,
    Journal,
    JournalIssue,
    Notification,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseRequest,
    Supplier,
)
from app.models.personal import OtpVerification, ReadingHistory, SavedBook, UserProfile
from app.utils.security import hash_password


def ensure_seed_data(db: Session) -> None:
    """Idempotently populate core institutional data when database is empty."""
    if db.query(Role).count() > 0 and db.query(User).count() > 0:
        return

    roles_data = [
        ("super_admin", "Super Admin", "Full system administration, libraries, roles, audit logs, and settings"),
        ("library_admin", "Library Admin", "Institutional library administration, approvals, budgets, and reports"),
        ("librarian", "Librarian", "Complete cataloguing, circulation, procurement, serials, and inventory"),
        ("assistant_librarian", "Assistant Librarian", "Front-desk circulation, member assistance, stock verification"),
        ("faculty", "Faculty", "Search, borrow, renew, reserve, recommend books, digital library access"),
        ("student", "Student", "Search, borrow, renew, reserve, view fines, digital library access"),
        ("guest", "Guest User", "Public OPAC search, reading room access, limited digital previews"),
    ]
    role_map: dict[str, Role] = {}
    for code, name, desc in roles_data:
        r = db.query(Role).filter(Role.code == code).first()
        if not r:
            r = Role(code=code, name=name, description=desc, is_system=True)
            db.add(r)
            db.flush()
        role_map[code] = r

    perms_data = [
        ("users.manage", "Manage Users & Approvals", "users"),
        ("roles.manage", "Manage Roles & Permissions", "users"),
        ("books.read", "View Catalogue", "books"),
        ("books.write", "Manage Catalogue", "books"),
        ("members.read", "View Members", "members"),
        ("members.write", "Manage Members", "members"),
        ("circulation.manage", "Manage Circulation", "circulation"),
        ("circulation.self", "Self Portal Circulation", "circulation"),
        ("fines.manage", "Manage Fines & Waivers", "fines"),
        ("fines.view_own", "View Own Fines", "fines"),
        ("acquisition.request", "Request Book Purchase", "acquisition"),
        ("acquisition.approve", "Approve Acquisitions", "acquisition"),
        ("acquisition.manage", "Manage Procurement", "acquisition"),
        ("serials.manage", "Manage Serials", "serials"),
        ("digital.read", "Access Digital Library", "digital"),
        ("digital.manage", "Manage Digital Library", "digital"),
        ("inventory.manage", "Manage Inventory", "inventory"),
        ("reports.view", "View Analytics & Reports", "reports"),
        ("audit.view", "View Audit Logs", "audit"),
        ("settings.manage", "Manage Library Settings", "settings"),
    ]
    perm_map: dict[str, Permission] = {}
    for code, name, mod in perms_data:
        p = db.query(Permission).filter(Permission.code == code).first()
        if not p:
            p = Permission(code=code, name=name, module=mod)
            db.add(p)
            db.flush()
        perm_map[code] = p

    matrix = {
        "super_admin": list(perm_map.keys()),
        "library_admin": [c for c in perm_map if c != "roles.manage"],
        "librarian": [
            "books.read", "books.write", "members.read", "members.write", "circulation.manage",
            "fines.manage", "acquisition.request", "acquisition.manage", "serials.manage",
            "digital.read", "digital.manage", "inventory.manage", "reports.view",
        ],
        "assistant_librarian": [
            "books.read", "books.write", "members.read", "members.write", "circulation.manage",
            "fines.manage", "serials.manage", "digital.read", "inventory.manage", "reports.view",
        ],
        "faculty": ["books.read", "circulation.self", "fines.view_own", "acquisition.request", "digital.read"],
        "student": ["books.read", "circulation.self", "fines.view_own", "digital.read"],
        "guest": ["books.read", "digital.read"],
    }
    for rcode, pcodes in matrix.items():
        r = role_map[rcode]
        for pcode in pcodes:
            p = perm_map[pcode]
            exists = db.query(RolePermission).filter_by(role_id=r.id, permission_id=p.id).first()
            if not exists:
                db.add(RolePermission(role_id=r.id, permission_id=p.id))

    lib = db.query(Library).filter(Library.code == "CENT-LIB").first()
    if not lib:
        lib = Library(
            code="CENT-LIB",
            name="Dr. S. R. Ranganathan Central Library",
            institution_name="National Institute of Digital Governance & Technology",
            address="Knowledge Avenue, Sector 14",
            city="New Delhi",
            state="Delhi",
            country="India",
            phone="+91-11-2659-1000",
            email="library@nidgt.ac.in",
            website="https://library.nidgt.ac.in",
        )
        db.add(lib)
        db.flush()

    b_main = Branch(library_id=lib.id, code="MAIN", name="Main Central Wing", location="Academic Block A")
    b_eng = Branch(library_id=lib.id, code="ENG", name="Engineering & Computing Annex", location="Technology Tower")
    b_ref = Branch(library_id=lib.id, code="REF", name="Archival & Reference Wing", location="Heritage Building")
    db.add_all([b_main, b_eng, b_ref])
    db.flush()

    d_cse = Department(library_id=lib.id, code="CSE", name="Computer Science & Engineering", head_name="Prof. Arvind Kulkarni")
    d_ece = Department(library_id=lib.id, code="ECE", name="Electronics & Communication", head_name="Prof. Meera Iyer")
    d_lis = Department(library_id=lib.id, code="LIS", name="Library & Information Science", head_name="Dr. R. K. Deshmukh")
    d_mgmt = Department(library_id=lib.id, code="MGMT", name="Public Policy & Management", head_name="Prof. Sunita Menon")
    d_adm = Department(library_id=lib.id, code="ADMIN", name="Central Administration", head_name="Sh. Rajeshwar Rao")
    db.add_all([d_cse, d_ece, d_lis, d_mgmt, d_adm])
    db.flush()

    mc_ug = MembershipCategory(code="UG_STUDENT", name="Undergraduate Student", max_books=4, loan_days=14, max_renewals=2, fine_per_day=Decimal("2.00"), max_fine_limit=Decimal("500.00"), reservation_limit=3, validity_months=12)
    mc_pg = MembershipCategory(code="PG_STUDENT", name="Postgraduate / Research Scholar", max_books=6, loan_days=21, max_renewals=3, fine_per_day=Decimal("2.00"), max_fine_limit=Decimal("750.00"), reservation_limit=4, validity_months=24)
    mc_fac = MembershipCategory(code="FACULTY", name="Faculty Member", max_books=12, loan_days=45, max_renewals=4, fine_per_day=Decimal("1.00"), max_fine_limit=Decimal("1000.00"), reservation_limit=5, validity_months=60)
    mc_stf = MembershipCategory(code="STAFF", name="Institutional Staff", max_books=5, loan_days=21, max_renewals=2, fine_per_day=Decimal("2.00"), max_fine_limit=Decimal("500.00"), reservation_limit=2, validity_months=36)
    mc_gst = MembershipCategory(code="GUEST", name="Guest / Visiting Scholar", max_books=2, loan_days=7, max_renewals=1, fine_per_day=Decimal("5.00"), max_fine_limit=Decimal("300.00"), reservation_limit=1, validity_months=3)
    db.add_all([mc_ug, mc_pg, mc_fac, mc_stf, mc_gst])
    db.flush()

    users_seed = [
        ("superadmin", "superadmin@granthalaya.edu", "Admin@123", "Vikramaditya Sen", "super_admin", b_main.id, d_adm.id),
        ("libadmin", "libadmin@granthalaya.edu", "LibAdmin@123", "Dr. Ananya Chatterjee", "library_admin", b_main.id, d_lis.id),
        ("librarian", "librarian@granthalaya.edu", "Librarian@123", "Raghavendra Nair", "librarian", b_main.id, d_lis.id),
        ("assistant", "assistant@granthalaya.edu", "Assist@123", "Priya Verma", "assistant_librarian", b_eng.id, d_lis.id),
        ("faculty1", "sharma.faculty@granthalaya.edu", "Faculty@123", "Prof. Siddharth Sharma", "faculty", b_eng.id, d_cse.id),
        ("student1", "aarav.student@granthalaya.edu", "Student@123", "Aarav Patel", "student", b_main.id, d_cse.id),
        ("guest1", "guest@granthalaya.edu", "Guest@123", "Dr. Elena Rostova (Visiting)", "guest", b_ref.id, d_mgmt.id),
    ]
    user_map: dict[str, User] = {}
    for uname, email, pwd, fname, rcode, bid, did in users_seed:
        u = User(
            username=uname,
            email=email,
            password_hash=hash_password(pwd),
            full_name=fname,
            role_id=role_map[rcode].id,
            library_id=lib.id,
            branch_id=bid,
            department_id=did,
            is_active=True,
            is_approved=True,
            is_verified=True,
        )
        db.add(u)
        db.flush()
        user_map[uname] = u

    today = date.today()
    m_fac = Member(user_id=user_map["faculty1"].id, member_code="MEM-FAC-0001", barcode="MBR000001", category_id=mc_fac.id, library_id=lib.id, branch_id=b_eng.id, department_id=d_cse.id, full_name="Prof. Siddharth Sharma", enrollment_number="FAC-CSE-014", course="Computer Science", designation="Associate Professor", email="sharma.faculty@granthalaya.edu", phone="+91-9810000005", issue_date=today - timedelta(days=180), expiry_date=today + timedelta(days=1460), status="active")
    m_stu = Member(user_id=user_map["student1"].id, member_code="MEM-STU-0001", barcode="MBR000002", category_id=mc_ug.id, library_id=lib.id, branch_id=b_main.id, department_id=d_cse.id, full_name="Aarav Patel", enrollment_number="2024CSE1042", course="B.Tech CSE", designation="3rd Year Student", email="aarav.student@granthalaya.edu", phone="+91-9810000006", issue_date=today - timedelta(days=90), expiry_date=today + timedelta(days=275), status="active")
    m_gst = Member(user_id=user_map["guest1"].id, member_code="MEM-GST-0001", barcode="MBR000003", category_id=mc_gst.id, library_id=lib.id, branch_id=b_ref.id, department_id=d_mgmt.id, full_name="Dr. Elena Rostova (Visiting)", enrollment_number="VIS-2026-09", course="Public Policy", designation="Visiting Fellow", email="guest@granthalaya.edu", phone="+91-9810000007", issue_date=today - timedelta(days=10), expiry_date=today + timedelta(days=80), status="active")
    m_pg = Member(member_code="MEM-STU-0002", barcode="MBR000004", category_id=mc_pg.id, library_id=lib.id, branch_id=b_eng.id, department_id=d_ece.id, full_name="Neha Krishnan", enrollment_number="2025ECE2018", course="M.Tech VLSI", designation="PG Scholar", email="neha.krishnan@nidgt.ac.in", phone="+91-9810000012", issue_date=today - timedelta(days=60), expiry_date=today + timedelta(days=670), status="active")
    db.add_all([m_fac, m_stu, m_gst, m_pg])
    db.flush()

    a1 = Author(name="Thomas H. Cormen", sort_name="Cormen, Thomas H.", nationality="American")
    a2 = Author(name="Robert C. Martin", sort_name="Martin, Robert C.", nationality="American")
    a3 = Author(name="Martin Kleppmann", sort_name="Kleppmann, Martin", nationality="German")
    a4 = Author(name="S. R. Ranganathan", sort_name="Ranganathan, S. R.", nationality="Indian")
    a5 = Author(name="Abraham Silberschatz", sort_name="Silberschatz, Abraham", nationality="Israeli-American")
    db.add_all([a1, a2, a3, a4, a5])

    p1 = Publisher(name="MIT Press", code="MITP", city="Cambridge", country="USA")
    p2 = Publisher(name="Pearson Education", code="PEAR", city="London", country="UK")
    p3 = Publisher(name="O'Reilly Media", code="ORLY", city="Sebastopol", country="USA")
    p4 = Publisher(name="Ess Ess Publications", code="ESS", city="New Delhi", country="India")
    db.add_all([p1, p2, p3, p4])

    c1 = Category(name="Computer Science", code="CS", description="Algorithms, Software Engineering, Systems, AI")
    c2 = Category(name="Library & Information Science", code="LIS", description="Classification, Cataloguing, Digital Libraries")
    c3 = Category(name="Reference & Encyclopedias", code="REF", description="Handbooks and Standard References")
    db.add_all([c1, c2, c3])

    s1 = Subject(name="Data Structures & Algorithms", code="DSA")
    s2 = Subject(name="Database & Distributed Systems", code="DBMS")
    s3 = Subject(name="Library Classification Theory", code="LCT")
    db.add_all([s1, s2, s3])

    cl1 = Classification(scheme="DDC", code="005.1", title="Computer Programming & Algorithms")
    cl2 = Classification(scheme="DDC", code="005.74", title="Data Files and Databases")
    cl3 = Classification(scheme="DDC", code="025.4", title="Subject Analysis and Control")
    db.add_all([cl1, cl2, cl3])
    db.flush()

    bk1 = Book(
        isbn13="9780262046305", isbn10="026204630X", title="Introduction to Algorithms",
        subtitle="Comprehensive Guide to Algorithm Design & Analysis", edition="4th Edition",
        publication_year=2022, language="English", pages=1312, price=Decimal("1250.00"),
        publisher_id=p1.id, category_id=c1.id, subject_id=s1.id, classification_id=cl1.id,
        ddc_number="005.1", udc_number="004.421", call_number="005.1 COR",
        description="Standard graduate and undergraduate textbook on algorithms.",
        marc21_json={"020": {"a": "9780262046305"}, "082": {"a": "005.1"}, "100": {"a": "Cormen, Thomas H."}, "245": {"a": "Introduction to Algorithms"}},
        dublin_core_json={"title": "Introduction to Algorithms", "creator": "Thomas H. Cormen", "identifier": "9780262046305", "language": "en"},
        is_popular=True, library_id=lib.id, total_copies=2, available_copies=1, created_by=user_map["librarian"].id,
    )
    bk2 = Book(
        isbn13="9780132350884", isbn10="0132350882", title="Clean Code",
        subtitle="A Handbook of Agile Software Craftsmanship", edition="1st Edition",
        publication_year=2008, language="English", pages=464, price=Decimal("899.00"),
        publisher_id=p2.id, category_id=c1.id, subject_id=s1.id, classification_id=cl1.id,
        ddc_number="005.1", udc_number="004.41", call_number="005.1 MAR",
        description="Practical principles for writing maintainable, clean software.",
        marc21_json={"020": {"a": "9780132350884"}, "082": {"a": "005.1"}, "100": {"a": "Martin, Robert C."}, "245": {"a": "Clean Code"}},
        dublin_core_json={"title": "Clean Code", "creator": "Robert C. Martin", "identifier": "9780132350884", "language": "en"},
        is_popular=True, library_id=lib.id, total_copies=2, available_copies=2, created_by=user_map["librarian"].id,
    )
    bk3 = Book(
        isbn13="9781449373320", isbn10="1449373321", title="Designing Data-Intensive Applications",
        subtitle="The Big Ideas Behind Reliable, Scalable, and Maintainable Systems", edition="1st Edition",
        publication_year=2017, language="English", pages=616, price=Decimal("1450.00"),
        publisher_id=p3.id, category_id=c1.id, subject_id=s2.id, classification_id=cl2.id,
        ddc_number="005.74", udc_number="004.65", call_number="005.74 KLE",
        description="Deep dive into distributed databases, replication, consensus, and stream processing.",
        marc21_json={"020": {"a": "9781449373320"}, "082": {"a": "005.74"}, "100": {"a": "Kleppmann, Martin"}, "245": {"a": "Designing Data-Intensive Applications"}},
        dublin_core_json={"title": "Designing Data-Intensive Applications", "creator": "Martin Kleppmann", "identifier": "9781449373320", "language": "en"},
        is_popular=True, library_id=lib.id, total_copies=2, available_copies=1, created_by=user_map["librarian"].id,
    )
    bk4 = Book(
        isbn13="9788170001232", isbn10="8170001234", title="Five Laws of Library Science",
        subtitle="Foundational Treatise on Library Organization", edition="Reprint",
        publication_year=2006, language="English", pages=449, price=Decimal("450.00"),
        publisher_id=p4.id, category_id=c2.id, subject_id=s3.id, classification_id=cl3.id,
        ddc_number="025.4", udc_number="025.4", call_number="025.4 RAN",
        description="Classic work by Dr. S. R. Ranganathan.",
        material_type="reference", is_reference_only=True, library_id=lib.id, total_copies=1, available_copies=1, created_by=user_map["librarian"].id,
    )
    db.add_all([bk1, bk2, bk3, bk4])
    db.flush()

    db.add_all([
        BookAuthor(book_id=bk1.id, author_id=a1.id, role="author", author_order=1),
        BookAuthor(book_id=bk2.id, author_id=a2.id, role="author", author_order=1),
        BookAuthor(book_id=bk3.id, author_id=a3.id, role="author", author_order=1),
        BookAuthor(book_id=bk4.id, author_id=a4.id, role="author", author_order=1),
    ])

    cp1 = BookCopy(book_id=bk1.id, accession_number="ACC-2026-0001", barcode="BK00000101", branch_id=b_eng.id, rack_number="R-CS-01", shelf_number="S-01", condition_status="good", availability_status="issued", purchase_price=Decimal("1250.00"))
    cp2 = BookCopy(book_id=bk1.id, accession_number="ACC-2026-0002", barcode="BK00000102", branch_id=b_eng.id, rack_number="R-CS-01", shelf_number="S-01", condition_status="good", availability_status="available", purchase_price=Decimal("1250.00"))
    cp3 = BookCopy(book_id=bk2.id, accession_number="ACC-2026-0003", barcode="BK00000201", branch_id=b_eng.id, rack_number="R-CS-02", shelf_number="S-01", condition_status="good", availability_status="available", purchase_price=Decimal("899.00"))
    cp4 = BookCopy(book_id=bk2.id, accession_number="ACC-2026-0004", barcode="BK00000202", branch_id=b_main.id, rack_number="R-CS-02", shelf_number="S-02", condition_status="good", availability_status="available", purchase_price=Decimal("899.00"))
    cp5 = BookCopy(book_id=bk3.id, accession_number="ACC-2026-0005", barcode="BK00000301", branch_id=b_eng.id, rack_number="R-CS-03", shelf_number="S-01", condition_status="good", availability_status="issued", purchase_price=Decimal("1450.00"))
    cp6 = BookCopy(book_id=bk3.id, accession_number="ACC-2026-0006", barcode="BK00000302", branch_id=b_eng.id, rack_number="R-CS-03", shelf_number="S-01", condition_status="good", availability_status="available", purchase_price=Decimal("1450.00"))
    cp7 = BookCopy(book_id=bk4.id, accession_number="ACC-2026-0007", barcode="BK00000401", branch_id=b_ref.id, rack_number="R-REF-01", shelf_number="S-01", condition_status="good", availability_status="available", purchase_price=Decimal("450.00"))
    db.add_all([cp1, cp2, cp3, cp4, cp5, cp6, cp7])
    db.flush()

    now = datetime.now()
    iss1 = BookIssue(issue_number="ISS-2026-0001", copy_id=cp1.id, book_id=bk1.id, member_id=m_stu.id, issued_by=user_map["librarian"].id, issue_date=now - timedelta(days=20), due_date=now - timedelta(days=6), status="overdue")
    iss2 = BookIssue(issue_number="ISS-2026-0002", copy_id=cp5.id, book_id=bk3.id, member_id=m_fac.id, issued_by=user_map["librarian"].id, issue_date=now - timedelta(days=5), due_date=now + timedelta(days=40), status="issued")
    db.add_all([iss1, iss2])
    db.flush()

    db.add(Fine(fine_number="FIN-2026-0001", member_id=m_stu.id, issue_id=iss1.id, fine_type="overdue", amount=Decimal("12.00"), balance_amount=Decimal("12.00"), status="unpaid", reason="6 days overdue @ 2.00/day"))
    db.add(Reservation(reservation_number="RES-2026-0001", book_id=bk3.id, member_id=m_pg.id, queue_position=1, status="waiting"))

    sup1 = Supplier(code="SUP-001", name="Academic Book Distributors Pvt. Ltd.", contact_person="Suresh Malhotra", email="orders@academicbooks.in", phone="+91-11-4100-2200", gst_number="07AABCA1234F1Z5")
    db.add(sup1)
    db.flush()

    pr1 = PurchaseRequest(request_number="PR-2026-001", requested_by=user_map["faculty1"].id, department_id=d_cse.id, title="Distributed Systems: Principles and Paradigms", author_names="Maarten van Steen, Andrew S. Tanenbaum", isbn="9789081540636", quantity=5, estimated_price=Decimal("1350.00"), status="approved", approved_by=user_map["libadmin"].id, approved_at=now)
    db.add(pr1)
    db.flush()

    po1 = PurchaseOrder(po_number="PO-2026-001", request_id=pr1.id, supplier_id=sup1.id, library_id=lib.id, created_by=user_map["librarian"].id, approved_by=user_map["libadmin"].id, order_date=today - timedelta(days=15), total_amount=Decimal("6412.50"), budget_head="CSE Department Grant 2026", status="ordered")
    db.add(po1)
    db.flush()
    db.add(PurchaseOrderItem(po_id=po1.id, title="Distributed Systems: Principles and Paradigms", author_names="Maarten van Steen, Andrew S. Tanenbaum", isbn="9789081540636", quantity=5, unit_price=Decimal("1282.50"), total_price=Decimal("6412.50")))
    db.add(Invoice(invoice_number="INV-2026-001", po_id=po1.id, supplier_id=sup1.id, invoice_date=today - timedelta(days=2), subtotal=Decimal("6750.00"), discount_amount=Decimal("337.50"), total_amount=Decimal("6412.50"), payment_status="pending"))

    j1 = Journal(title="Communications of the ACM", issn="0001-0782", serial_type="journal", publisher_id=p1.id, subject_id=s1.id, category_id=c1.id, frequency="monthly", subscription_number="SUB-ACM-2026", subscription_start=date(2026, 1, 1), subscription_end=date(2026, 12, 31), annual_cost=Decimal("18500.00"), rack_location="PER-RACK-01")
    db.add(j1)
    db.flush()
    db.add(JournalIssue(journal_id=j1.id, volume="Vol. 69", issue_number="Issue 11", publication_date=date(2026, 11, 1), received_date=date(2026, 11, 9), barcode="JRN-ACM-6911", status="received"))
    db.add(JournalIssue(journal_id=j1.id, volume="Vol. 69", issue_number="Issue 12", publication_date=date(2026, 12, 1), barcode="JRN-ACM-6912", status="expected"))

    db.add(DigitalResource(title="Open Data Structures (in Python)", subtitle="Open-Access Textbook", resource_type="ebook", author_names="Pat Morin", publisher_name="Athabasca University Press", publication_year=2021, category_id=c1.id, subject_id=s1.id, external_url="https://opendatastructures.org/", license_type="open_access", allow_download=True, uploaded_by=user_map["librarian"].id))
    db.add(Notification(user_id=user_map["student1"].id, member_id=m_stu.id, notification_type="overdue", title="Overdue Book Alert", message="Your borrowed copy ACC-2026-0001 is overdue.", channel="in_app"))
    db.add(InventoryVerification(verification_code="INV-VER-2026-01", title="Q4 CS Wing Audit", library_id=lib.id, branch_id=b_eng.id, rack_filter="R-CS", conducted_by=user_map["assistant"].id, total_expected=4, total_verified=2, status="in_progress"))

    for key, val, grp, vtype, desc in [
        ("library_name", "Dr. S. R. Ranganathan Central Library", "general", "string", "Primary library display name"),
        ("currency_symbol", "INR", "finance", "string", "Default currency"),
        ("default_fine_per_day", "2.00", "fines", "float", "Default daily fine"),
        ("lost_book_multiplier", "1.5", "fines", "float", "Lost item replacement multiplier"),
        ("reservation_hold_hours", "48", "circulation", "int", "Reservation hold window"),
        ("require_user_approval", "true", "security", "bool", "Require admin approval for self-registration"),
    ]:
        db.add(LibrarySetting(setting_key=key, setting_value=val, setting_group=grp, value_type=vtype, description=desc))

    db.commit()


def clean_reset_database(db: Session, keep_user_id: int | None = None) -> dict:
    """
    Remove all operational & demo data (books, copies, members, students, faculty,
    circulation, fines, acquisitions, serials, digital resources, donations,
    notifications, audit logs, and non-super-admin accounts), preserving only
    system RBAC roles/permissions, library setup, categories, and Super Admin login.
    """
    from app.models.core import AuditLog

    if keep_user_id is None:
        sa_role = db.query(Role).filter(Role.code == "super_admin").first()
        if sa_role:
            sa_user = db.query(User).filter(User.role_id == sa_role.id).order_by(User.id.asc()).first()
            if sa_user:
                keep_user_id = sa_user.id

    deleted_counts = {}
    for model_cls in [
        InventoryVerificationItem,
        InventoryVerification,
        BookDonation,
        FinePayment,
        Fine,
        Renewal,
        BookReturn,
        BookIssue,
        Reservation,
        PurchaseOrderItem,
        Invoice,
        PurchaseOrder,
        PurchaseRequest,
        Supplier,
        JournalIssue,
        Journal,
        BarcodeRecord,
        ReadingHistory,
        SavedBook,
        OtpVerification,
        Notification,
        AuditLog,
        BookCopy,
        BookAuthor,
        Book,
        Author,
        Publisher,
        Category,
        Subject,
        Classification,
        DigitalResource,
        Member,
    ]:
        deleted_counts[model_cls.__tablename__] = db.query(model_cls).delete(synchronize_session=False)

    if keep_user_id is not None:
        deleted_counts["user_profiles"] = (
            db.query(UserProfile).filter(UserProfile.user_id != keep_user_id).delete(synchronize_session=False)
        )
        deleted_counts["users"] = (
            db.query(User).filter(User.id != keep_user_id).delete(synchronize_session=False)
        )
        # Ensure preserved Super Admin remains permanently active & verified
        sa = db.get(User, keep_user_id)
        if sa:
            sa.is_active = True
            sa.is_approved = True
            sa.is_verified = True
            sa.is_permanent_active = True
            sa.access_expires_at = None
    else:
        deleted_counts["user_profiles"] = db.query(UserProfile).delete(synchronize_session=False)
        deleted_counts["users"] = db.query(User).delete(synchronize_session=False)

    db.commit()
    return deleted_counts
