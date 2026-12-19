from datetime import date, datetime, timedelta
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models.core import (
    AuditLog,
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
from app.models.personal import OtpVerification, ReadingHistory, SavedBook, UserProfile, UserSession
from app.utils.security import hash_password


def _get_or_create_role(db: Session, code: str, name: str, desc: str) -> Role:
    r = db.query(Role).filter(Role.code == code).first()
    if not r:
        r = Role(code=code, name=name, description=desc, is_system=True)
        db.add(r)
        db.flush()
    return r


def ensure_seed_data(db: Session) -> None:
    """Idempotently populate system roles, institutional structure, and real Open Library seed data."""
    if db.query(Role).count() > 0 and db.query(User).count() > 0:
        return
    seed_fresh_real_library_data(db, reset_first=False)


def clean_reset_database(
    db: Session,
    keep_user_id: int | None = None,
    keep_superadmin: bool = True,
    commit: bool = True,
) -> dict:
    """
    Remove all operational & demo data (books, copies, members, students, faculty,
    circulation, fines, acquisitions, serials, digital resources, donations,
    notifications, audit logs, and non-super-admin accounts), preserving only
    system RBAC roles/permissions, library setup, categories, and optionally Super Admin login.
    """
    if keep_superadmin and keep_user_id is None:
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

    if keep_superadmin and keep_user_id is not None:
        db.query(UserSession).filter(UserSession.user_id != keep_user_id).delete(synchronize_session=False)
        deleted_counts["user_profiles"] = (
            db.query(UserProfile).filter(UserProfile.user_id != keep_user_id).delete(synchronize_session=False)
        )
        deleted_counts["users"] = (
            db.query(User).filter(User.id != keep_user_id).delete(synchronize_session=False)
        )
        sa = db.get(User, keep_user_id)
        if sa:
            sa.is_active = True
            sa.is_approved = True
            sa.is_verified = True
            sa.is_permanent_active = True
            sa.access_expires_at = None
    else:
        db.query(UserSession).delete(synchronize_session=False)
        deleted_counts["user_profiles"] = db.query(UserProfile).delete(synchronize_session=False)
        deleted_counts["users"] = db.query(User).delete(synchronize_session=False)

    if commit:
        db.commit()
    return deleted_counts


def seed_fresh_real_library_data(db: Session, reset_first: bool = True) -> dict:
    """
    Populate GRANTHIKA with genuine published textbooks fetched from Open Library
    (with real ISBN-13s, real authors, real publishers, real page counts, and real Open Library cover URLs),
    real academic journals, open-access digital books, multi-branch students & faculty,
    and active circulation/acquisition records in minimal SQL round trips.
    """
    if reset_first:
        clean_reset_database(db, keep_superadmin=False, commit=False)

    roles_data = [
        ("super_admin", "Super Admin", "Full system administration, libraries, roles, audit logs, and settings"),
        ("library_admin", "Library Admin", "Institutional library administration, approvals, budgets, and reports"),
        ("librarian", "Librarian", "Complete cataloguing, circulation, procurement, serials, and inventory"),
        ("assistant_librarian", "Assistant Librarian", "Front-desk circulation, member assistance, stock verification"),
        ("faculty", "Faculty", "Search, borrow, renew, reserve, recommend books, digital library access"),
        ("student", "Student", "Search, borrow, renew, reserve, view fines, digital library access"),
        ("guest", "Guest User", "Public OPAC search, reading room access, limited digital previews"),
    ]
    role_map = {code: _get_or_create_role(db, code, name, desc) for code, name, desc in roles_data}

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
            if not db.query(RolePermission).filter_by(role_id=r.id, permission_id=p.id).first():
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

    def get_branch(code: str, name: str, location: str) -> Branch:
        b = db.query(Branch).filter(Branch.code == code).first()
        if not b:
            b = Branch(library_id=lib.id, code=code, name=name, location=location)
            db.add(b)
            db.flush()
        return b

    b_main = get_branch("MAIN", "Main Central Wing", "Academic Block A")
    b_eng = get_branch("ENG", "Engineering & Computing Annex", "Technology Tower")
    b_ref = get_branch("REF", "Archival & Reference Wing", "Heritage Building")

    def get_dept(code: str, name: str, head: str) -> Department:
        d = db.query(Department).filter(Department.code == code).first()
        if not d:
            d = Department(library_id=lib.id, code=code, name=name, head_name=head)
            db.add(d)
            db.flush()
        return d

    d_cse = get_dept("CSE", "Computer Science & Engineering", "Prof. Arvind Kulkarni")
    d_ece = get_dept("ECE", "Electronics & Communication", "Prof. Meera Iyer")
    d_lis = get_dept("LIS", "Library & Information Science", "Dr. R. K. Deshmukh")
    d_mgmt = get_dept("MGMT", "Public Policy & Management", "Prof. Sunita Menon")
    d_adm = get_dept("ADMIN", "Central Administration", "Sh. Rajeshwar Rao")
    d_ai = get_dept("AIML", "Artificial Intelligence & Data Science", "Prof. Siddharth Sharma")

    def get_mcat(code: str, name: str, max_b: int, days: int, ren: int, fine: str, cap: str, res: int, val_m: int) -> MembershipCategory:
        mc = db.query(MembershipCategory).filter(MembershipCategory.code == code).first()
        if not mc:
            mc = MembershipCategory(
                code=code, name=name, max_books=max_b, loan_days=days, max_renewals=ren,
                fine_per_day=Decimal(fine), max_fine_limit=Decimal(cap),
                reservation_limit=res, validity_months=val_m,
            )
            db.add(mc)
            db.flush()
        return mc

    mc_ug = get_mcat("UG_STUDENT", "Undergraduate Student", 4, 14, 2, "2.00", "500.00", 3, 12)
    mc_pg = get_mcat("PG_STUDENT", "Postgraduate / Research Scholar", 6, 21, 3, "2.00", "750.00", 4, 24)
    mc_fac = get_mcat("FACULTY", "Faculty Member", 12, 45, 4, "1.00", "1000.00", 5, 60)
    mc_stf = get_mcat("STAFF", "Institutional Staff", 5, 21, 2, "2.00", "500.00", 2, 36)
    mc_gst = get_mcat("GUEST", "Guest / Visiting Scholar", 2, 7, 1, "5.00", "300.00", 1, 3)

    # Core 7 institutional roles + additional fresh real student & faculty accounts
    users_seed = [
        ("superadmin", "superadmin@granthalaya.edu", "Admin@123", "Vikramaditya Sen", "super_admin", b_main.id, d_adm.id, "EMP-ADM-001", "Administration", "Staff"),
        ("libadmin", "libadmin@granthalaya.edu", "LibAdmin@123", "Dr. Ananya Chatterjee", "library_admin", b_main.id, d_lis.id, "EMP-LIB-002", "Library & Info Science", "Staff"),
        ("librarian", "librarian@granthalaya.edu", "Librarian@123", "Raghavendra Nair", "librarian", b_main.id, d_lis.id, "EMP-LIB-003", "Library & Info Science", "Staff"),
        ("assistant", "assistant@granthalaya.edu", "Assist@123", "Priya Verma", "assistant_librarian", b_eng.id, d_lis.id, "EMP-LIB-004", "Library & Info Science", "Staff"),
        ("faculty1", "sharma.faculty@granthalaya.edu", "Faculty@123", "Prof. Siddharth Sharma", "faculty", b_eng.id, d_cse.id, "FAC-CSE-014", "CSE", "Faculty / Staff"),
        ("faculty2", "iyer.ece@granthalaya.edu", "Faculty@123", "Prof. Meera Iyer", "faculty", b_eng.id, d_ece.id, "FAC-ECE-009", "ECE", "Faculty / Staff"),
        ("student1", "aarav.student@granthalaya.edu", "Student@123", "Aarav Patel", "student", b_main.id, d_cse.id, "2024CSE1042", "CSE", "3rd Year"),
        ("student2", "diya.aiml@granthalaya.edu", "Student@123", "Diya Deshmukh", "student", b_eng.id, d_ai.id, "2024AIML018", "AI & ML", "3rd Year"),
        ("student3", "rohan.ece@granthalaya.edu", "Student@123", "Rohan Kulkarni", "student", b_eng.id, d_ece.id, "2025ECE109", "ECE", "2nd Year"),
        ("guest1", "guest@granthalaya.edu", "Guest@123", "Dr. Elena Rostova (Visiting)", "guest", b_ref.id, d_mgmt.id, "VIS-2026-09", "Public Policy", "Visiting Fellow"),
    ]
    user_map: dict[str, User] = {}
    profiles_pending: list[tuple[User, str, str, str]] = []
    for uname, email, pwd, fname, rcode, bid, did, roll, br_name, yr in users_seed:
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
            is_permanent_active=True,
            access_expires_at=None,
        )
        db.add(u)
        user_map[uname] = u
        profiles_pending.append((u, roll, br_name, yr))
    db.flush()
    db.add_all([
        UserProfile(user_id=u.id, roll_number=roll, branch_name=br_name, academic_year=yr, preferred_language="English", reading_goal_books=18)
        for u, roll, br_name, yr in profiles_pending
    ])

    today = date.today()
    m_fac = Member(user_id=user_map["faculty1"].id, member_code="MEM-FAC-0001", barcode="MBR000001", category_id=mc_fac.id, library_id=lib.id, branch_id=b_eng.id, department_id=d_cse.id, full_name="Prof. Siddharth Sharma", enrollment_number="FAC-CSE-014", course="CSE", designation="Faculty / Staff", email="sharma.faculty@granthalaya.edu", phone="+91-9810000005", issue_date=today - timedelta(days=180), expiry_date=today + timedelta(days=1460), status="active")
    m_fac2 = Member(user_id=user_map["faculty2"].id, member_code="MEM-FAC-0002", barcode="MBR000005", category_id=mc_fac.id, library_id=lib.id, branch_id=b_eng.id, department_id=d_ece.id, full_name="Prof. Meera Iyer", enrollment_number="FAC-ECE-009", course="ECE", designation="Faculty / Staff", email="iyer.ece@granthalaya.edu", phone="+91-9810000015", issue_date=today - timedelta(days=120), expiry_date=today + timedelta(days=1500), status="active")
    m_stu = Member(user_id=user_map["student1"].id, member_code="MEM-STU-0001", barcode="MBR000002", category_id=mc_ug.id, library_id=lib.id, branch_id=b_main.id, department_id=d_cse.id, full_name="Aarav Patel", enrollment_number="2024CSE1042", course="CSE", designation="3rd Year", email="aarav.student@granthalaya.edu", phone="+91-9810000006", issue_date=today - timedelta(days=90), expiry_date=today + timedelta(days=275), status="active")
    m_stu2 = Member(user_id=user_map["student2"].id, member_code="MEM-STU-0003", barcode="MBR000006", category_id=mc_ug.id, library_id=lib.id, branch_id=b_eng.id, department_id=d_ai.id, full_name="Diya Deshmukh", enrollment_number="2024AIML018", course="AI & ML", designation="3rd Year", email="diya.aiml@granthalaya.edu", phone="+91-9810000021", issue_date=today - timedelta(days=75), expiry_date=today + timedelta(days=290), status="active")
    m_stu3 = Member(user_id=user_map["student3"].id, member_code="MEM-STU-0004", barcode="MBR000007", category_id=mc_ug.id, library_id=lib.id, branch_id=b_eng.id, department_id=d_ece.id, full_name="Rohan Kulkarni", enrollment_number="2025ECE109", course="ECE", designation="2nd Year", email="rohan.ece@granthalaya.edu", phone="+91-9810000022", issue_date=today - timedelta(days=45), expiry_date=today + timedelta(days=320), status="active")
    m_gst = Member(user_id=user_map["guest1"].id, member_code="MEM-GST-0001", barcode="MBR000003", category_id=mc_gst.id, library_id=lib.id, branch_id=b_ref.id, department_id=d_mgmt.id, full_name="Dr. Elena Rostova (Visiting)", enrollment_number="VIS-2026-09", course="Public Policy", designation="Visiting Fellow", email="guest@granthalaya.edu", phone="+91-9810000007", issue_date=today - timedelta(days=10), expiry_date=today + timedelta(days=80), status="active")
    m_pg = Member(member_code="MEM-STU-0002", barcode="MBR000004", category_id=mc_pg.id, library_id=lib.id, branch_id=b_eng.id, department_id=d_ece.id, full_name="Neha Krishnan", enrollment_number="2025ECE2018", course="M.Tech VLSI", designation="PG / Research", email="neha.krishnan@nidgt.ac.in", phone="+91-9810000012", issue_date=today - timedelta(days=60), expiry_date=today + timedelta(days=670), status="active")
    m_stf = Member(member_code="MEM-STF-0001", barcode="MBR000008", category_id=mc_stf.id, library_id=lib.id, branch_id=b_main.id, department_id=d_adm.id, full_name="Kabir Malhotra", enrollment_number="STF-IT-044", course="IT Infrastructure", designation="Staff", email="kabir.staff@granthalaya.edu", phone="+91-9810000030", issue_date=today - timedelta(days=100), expiry_date=today + timedelta(days=900), status="active")
    db.add_all([m_fac, m_fac2, m_stu, m_stu2, m_stu3, m_gst, m_pg, m_stf])
    db.flush()

    # Categories, Subjects, Classifications
    def mk_cat(name: str, code: str, desc: str) -> Category:
        c = Category(name=name, code=code, description=desc)
        db.add(c)
        return c

    def mk_subj(name: str, code: str) -> Subject:
        s = Subject(name=name, code=code)
        db.add(s)
        return s

    def mk_cls(code: str, title: str) -> Classification:
        cl = Classification(scheme="DDC", code=code, title=title)
        db.add(cl)
        return cl

    c_cs = mk_cat("Computer Science & Software", "CS", "Algorithms, Systems, Programming, Databases")
    c_ai = mk_cat("Artificial Intelligence & Data Science", "AI", "Machine Learning, Deep Learning, Statistical Learning")
    c_ece = mk_cat("Electronics & Communication", "ECE", "VLSI, Microelectronics, Optical Fiber & Signals")
    c_math = mk_cat("Discrete & Engineering Mathematics", "MATH", "Discrete Math, Graph Theory, Combinatorics")
    c_lis = mk_cat("Library & Information Science", "LIS", "Classification, Cataloguing, Digital Libraries")
    c_ref = mk_cat("Reference & Handbooks", "REF", "Standard Institutional Reference Volumes")

    s_dsa = mk_subj("Data Structures & Algorithms", "DSA")
    s_sys = mk_subj("Operating Systems & Architecture", "SYS")
    s_db = mk_subj("Database & Distributed Systems", "DBMS")
    s_net = mk_subj("Computer Networks & Communications", "NET")
    s_ai = mk_subj("Machine Learning & AI", "AIML")
    s_ece = mk_subj("Analog & Digital Electronics", "ELEC")
    s_lct = mk_subj("Library Classification Theory", "LCT")

    cl_005_1 = mk_cls("005.1", "Computer Programming & Algorithms")
    cl_005_4 = mk_cls("005.43", "Operating Systems")
    cl_005_7 = mk_cls("005.74", "Data Files & Databases")
    cl_004_6 = mk_cls("004.6", "Computer Networks & Interfacing")
    cl_006_3 = mk_cls("006.3", "Artificial Intelligence & Machine Learning")
    cl_621_3 = mk_cls("621.38", "Electronics & Communication Engineering")
    cl_511 = mk_cls("511.1", "Discrete Mathematics")
    cl_025_4 = mk_cls("025.4", "Subject Analysis & Classification")
    db.flush()

    pub_cache: dict[str, Publisher] = {}
    auth_cache: dict[str, Author] = {}

    def get_pub(name: str, code: str) -> Publisher:
        if name not in pub_cache:
            p = Publisher(name=name, code=code)
            db.add(p)
            pub_cache[name] = p
        return pub_cache[name]

    def get_auth(name: str) -> Author:
        if name not in auth_cache:
            a = Author(name=name, sort_name=name)
            db.add(a)
            auth_cache[name] = a
        return auth_cache[name]

    # Genuine Open Library bibliographic entries fetched from openlibrary.org/api/books
    real_books = [
        ("9780262046305", "026204630X", "Introduction to Algorithms", "4th Edition", 2022, 1310, "1495.00", "MIT Press", "MITP", ["Thomas H. Cormen", "Charles E. Leiserson"], c_cs, s_dsa, cl_005_1, "005.1", "005.1 COR", "https://covers.openlibrary.org/b/isbn/9780262046305-M.jpg", "Standard comprehensive textbook on algorithm design, analysis, and data structures.", True, False, "book", "R-CS-01", "S-01", 3, 2),
        ("9780132350884", "0132350882", "Clean Code: A Handbook of Agile Software Craftsmanship", "1st Edition", 2008, 464, "899.00", "Prentice Hall", "PREN", ["Robert C. Martin"], c_cs, s_dsa, cl_005_1, "005.1", "005.1 MAR", "https://covers.openlibrary.org/b/isbn/9780132350884-M.jpg", "Practical principles and patterns for writing clean, maintainable code.", True, False, "book", "R-CS-02", "S-01", 2, 2),
        ("9781449373320", "1449373321", "Designing Data-Intensive Applications", "1st Edition", 2017, 624, "1650.00", "O'Reilly Media", "ORLY", ["Martin Kleppmann"], c_cs, s_db, cl_005_7, "005.74", "005.74 KLE", "https://covers.openlibrary.org/b/isbn/9781449373320-M.jpg", "The big ideas behind reliable, scalable, and maintainable distributed data systems.", True, False, "book", "R-CS-03", "S-01", 2, 1),
        ("9780131103627", "0131103628", "The C Programming Language", "2nd Edition", 1988, 272, "650.00", "Prentice Hall", "PREN", ["Brian W. Kernighan", "Dennis M. Ritchie"], c_cs, s_dsa, cl_005_1, "005.1", "005.1 KER", "https://covers.openlibrary.org/b/isbn/9780131103627-M.jpg", "Classic ANSI C reference by the creators of the C language.", True, False, "book", "R-CS-01", "S-02", 2, 2),
        ("9780201633610", "0201633612", "Design Patterns: Elements of Reusable Object-Oriented Software", "1st Edition", 1995, 395, "1199.00", "Addison-Wesley", "ADDW", ["Erich Gamma", "Richard Helm", "Ralph Johnson", "John Vlissides"], c_cs, s_dsa, cl_005_1, "005.1", "005.1 GAM", "https://covers.openlibrary.org/b/isbn/9780201633610-M.jpg", "Foundational Gang of Four catalog of object-oriented software design patterns.", True, False, "book", "R-CS-02", "S-01", 2, 2),
        ("9781119800361", "1119800366", "Operating System Concepts", "10th Edition", 2021, 1040, "1550.00", "John Wiley & Sons", "WILY", ["Abraham Silberschatz", "Peter Baer Galvin"], c_cs, s_sys, cl_005_4, "005.43", "005.43 SIL", "https://covers.openlibrary.org/b/isbn/9781119800361-M.jpg", "Core operating systems concepts covering processes, threads, scheduling, memory, and file systems.", True, False, "book", "R-CS-04", "S-01", 3, 2),
        ("9780133591620", "013359162X", "Modern Operating Systems", "4th Edition", 2015, 1136, "1390.00", "Pearson Education", "PEAR", ["Andrew S. Tanenbaum", "Herbert Bos"], c_cs, s_sys, cl_005_4, "005.43", "005.43 TAN", "https://covers.openlibrary.org/b/isbn/9780133591620-M.jpg", "Comprehensive guide to operating system architecture, virtualization, and security.", False, False, "book", "R-CS-04", "S-02", 2, 2),
        ("9780132126953", "0132126958", "Computer Networks", "5th Edition", 2011, 933, "1290.00", "Pearson Education", "PEAR", ["Andrew S. Tanenbaum", "David J. Wetherall"], c_cs, s_net, cl_004_6, "004.6", "004.6 TAN", "https://covers.openlibrary.org/b/isbn/9780132126953-M.jpg", "Layer-by-layer treatment of computer networking protocols from physical layer to application layer.", False, False, "book", "R-CS-05", "S-01", 2, 2),
        ("9780262035613", "0262035618", "Deep Learning", "1st Edition", 2017, 800, "1890.00", "MIT Press", "MITP", ["Ian Goodfellow", "Yoshua Bengio", "Aaron Courville"], c_ai, s_ai, cl_006_3, "006.3", "006.3 GOO", "https://covers.openlibrary.org/b/isbn/9780262035613-M.jpg", "Graduate textbook covering mathematical foundations, deep feedforward networks, CNNs, and RNNs.", True, False, "book", "R-AI-01", "S-01", 2, 1),
        ("9781492032649", "1492032646", "Hands-On Machine Learning with Scikit-Learn, Keras, and TensorFlow", "2nd Edition", 2019, 856, "1750.00", "O'Reilly Media", "ORLY", ["Aurélien Géron"], c_ai, s_ai, cl_006_3, "006.3", "006.3 GER", "https://covers.openlibrary.org/b/isbn/9781492032649-M.jpg", "Practical machine learning and deep neural networks using Python frameworks.", True, False, "book", "R-AI-01", "S-02", 2, 2),
        ("9780134610993", "0134610997", "Artificial Intelligence: A Modern Approach", "4th Edition", 2020, 1136, "1790.00", "Pearson Education", "PEAR", ["Stuart J. Russell", "Peter Norvig"], c_ai, s_ai, cl_006_3, "006.3", "006.3 RUS", "https://covers.openlibrary.org/b/isbn/9780134610993-M.jpg", "Definitive reference on search, logic, probabilistic reasoning, and machine learning in AI.", True, False, "book", "R-AI-02", "S-01", 2, 2),
        ("9780387848570", "0387848576", "The Elements of Statistical Learning", "2nd Edition", 2009, 745, "1950.00", "Springer", "SPRG", ["Trevor Hastie", "Robert Tibshirani"], c_ai, s_ai, cl_006_3, "006.3", "006.3 HAS", "https://covers.openlibrary.org/b/isbn/9780387848570-M.jpg", "Mathematical overview of supervised learning, regularization, trees, boosting, and SVMs.", False, False, "book", "R-AI-02", "S-02", 2, 2),
        ("9780321573513", "032157351X", "Algorithms", "4th Edition", 2011, 955, "1320.00", "Addison-Wesley", "ADDW", ["Robert Sedgewick", "Kevin Wayne"], c_cs, s_dsa, cl_005_1, "005.1", "005.1 SED", "https://covers.openlibrary.org/b/isbn/9780321573513-M.jpg", "Practical Java-based guide to sorting, searching, graphs, and string algorithms.", False, False, "book", "R-CS-01", "S-03", 2, 2),
        ("9780073523323", "0073523321", "Database System Concepts", "6th Edition", 2011, 1376, "1490.00", "McGraw-Hill", "MGH", ["Abraham Silberschatz", "Henry F. Korth"], c_cs, s_db, cl_005_7, "005.74", "005.74 SIL", "https://covers.openlibrary.org/b/isbn/9780073523323-M.jpg", "Relational model, SQL, query optimization, transactions, and storage architecture.", False, False, "book", "R-CS-03", "S-02", 2, 2),
        ("9780133943030", "0133943038", "Software Engineering", "10th Edition", 2015, 816, "1180.00", "Pearson Education", "PEAR", ["Ian Sommerville"], c_cs, s_dsa, cl_005_1, "005.1", "005.1 SOM", "https://covers.openlibrary.org/b/isbn/9780133943030-M.jpg", "Software processes, agile methodologies, requirements, verification, and reliability.", False, False, "book", "R-CS-02", "S-02", 2, 2),
        ("9780134092669", "013409266X", "Computer Systems: A Programmer's Perspective", "3rd Edition", 2015, 1128, "1620.00", "Pearson Education", "PEAR", ["Randal E. Bryant", "David R. O'Hallaron"], c_cs, s_sys, cl_005_4, "005.43", "005.43 BRY", "https://covers.openlibrary.org/b/isbn/9780134092669-M.jpg", "How programs execute at processor, assembly, memory hierarchy, linking, and concurrency levels.", False, False, "book", "R-CS-04", "S-03", 2, 2),
        ("9780128119051", "0128119055", "Computer Architecture: A Quantitative Approach", "6th Edition", 2019, 936, "1850.00", "Morgan Kaufmann", "MKAU", ["John L. Hennessy", "David A. Patterson"], c_cs, s_sys, cl_005_4, "005.43", "005.43 HEN", "https://covers.openlibrary.org/b/isbn/9780128119051-M.jpg", "RISC-V instruction sets, pipelining, memory hierarchy, and domain-specific accelerators.", False, False, "book", "R-CS-05", "S-02", 2, 2),
        ("9780984782857", "0984782850", "Cracking the Coding Interview", "6th Edition", 2015, 697, "990.00", "CareerCup", "CRCP", ["Gayle Laakmann McDowell"], c_cs, s_dsa, cl_005_1, "005.1", "005.1 MCD", "https://covers.openlibrary.org/b/isbn/9780984782857-M.jpg", "189 programming questions, data structure walkthroughs, and algorithm solutions.", False, False, "book", "R-CS-02", "S-03", 2, 2),
        ("9780132576277", "0132576279", "Data Structures and Algorithm Analysis in Java", "3rd Edition", 2012, 614, "950.00", "Pearson Education", "PEAR", ["Mark Allen Weiss"], c_cs, s_dsa, cl_005_1, "005.1", "005.1 WEI", "https://covers.openlibrary.org/b/isbn/9780132576277-M.jpg", "Algorithm analysis, balanced trees, hashing, heaps, and graph algorithms in Java.", False, False, "book", "R-CS-01", "S-04", 2, 2),
        ("9780199339136", "0199339139", "Microelectronic Circuits", "7th Edition", 2014, 1488, "1580.00", "Oxford University Press", "OUP", ["Adel S. Sedra", "Kenneth C. Smith"], c_ece, s_ece, cl_621_3, "621.38", "621.38 SED", "https://covers.openlibrary.org/b/isbn/9780199339136-M.jpg", "Semiconductor devices, amplifiers, operational amplifiers, CMOS digital circuits, and filters.", True, False, "book", "R-ECE-01", "S-01", 2, 2),
        ("9780073380711", "0073380717", "Optical Fiber Communications", "4th Edition", 2010, 688, "1340.00", "McGraw-Hill", "MGH", ["Gerd Keiser"], c_ece, s_net, cl_621_3, "621.38", "621.38 KEI", "https://covers.openlibrary.org/b/isbn/9780073380711-M.jpg", "Optical waveguides, LED/laser sources, photodetectors, WDM networks, and optical amplifiers.", False, False, "book", "R-ECE-02", "S-01", 2, 2),
        ("9780073383095", "0073383090", "Discrete Mathematics and Its Applications", "7th Edition", 2012, 1072, "1290.00", "McGraw-Hill", "MGH", ["Kenneth H. Rosen"], c_math, s_dsa, cl_511, "511.1", "511.1 ROS", "https://covers.openlibrary.org/b/isbn/9780073383095-M.jpg", "Logic, proofs, set theory, combinatorics, recurrence relations, and discrete probability.", False, False, "book", "R-MATH-01", "S-01", 2, 2),
        ("9788170001232", "8170001234", "Five Laws of Library Science", "Reprint", 2006, 449, "450.00", "Ess Ess Publications", "ESS", ["S. R. Ranganathan"], c_lis, s_lct, cl_025_4, "025.4", "025.4 RAN", None, "Classic foundational treatise on library organization by Dr. S. R. Ranganathan.", False, True, "reference", "R-REF-01", "S-01", 1, 1),
    ]

    # Pre-create publishers & authors in 1 batch flush
    for row in real_books:
        get_pub(row[7], row[8])
        for a_name in row[9]:
            get_auth(a_name)
    for pub_n, pub_c in [("ACM Press", "ACM"), ("IEEE Computer Society", "IEEE"), ("Nature Portfolio", "NATR"), ("IEEE", "IEEEM")]:
        get_pub(pub_n, pub_c)
    db.flush()

    created_books: list[Book] = []
    for isbn13, isbn10, title, edition, year, pages, price, pub_name, pub_code, auth_names, cat, subj, cls_obj, ddc, call_no, cover_url, desc, pop, ref_only, mat_type, rack, shelf, tot_c, avail_c in real_books:
        pub = pub_cache[pub_name]
        bk = Book(
            isbn13=isbn13,
            isbn10=isbn10,
            title=title,
            edition=edition,
            publication_year=year,
            language="English",
            pages=pages,
            price=Decimal(price),
            publisher_id=pub.id,
            category_id=cat.id,
            subject_id=subj.id,
            classification_id=cls_obj.id,
            ddc_number=ddc,
            call_number=call_no,
            cover_image_url=cover_url,
            description=desc,
            marc21_json={"020": {"a": isbn13}, "082": {"a": ddc}, "100": {"a": auth_names[0]}, "245": {"a": title}},
            dublin_core_json={"title": title, "creator": ", ".join(auth_names), "identifier": isbn13, "language": "en"},
            material_type=mat_type,
            is_popular=pop,
            is_reference_only=ref_only,
            library_id=lib.id,
            total_copies=tot_c,
            available_copies=avail_c,
            created_by=user_map["librarian"].id,
        )
        db.add(bk)
        created_books.append(bk)
    db.flush()

    created_copies_by_isbn: dict[str, list[BookCopy]] = {}
    acc_seq = 1
    for idx, (bk, row) in enumerate(zip(created_books, real_books), start=1):
        isbn13, _, _, _, _, _, price, _, _, auth_names, _, _, _, _, _, _, _, _, ref_only, _, rack, shelf, tot_c, avail_c = row
        for order_i, a_name in enumerate(auth_names, start=1):
            db.add(BookAuthor(book_id=bk.id, author_id=auth_cache[a_name].id, role="author", author_order=order_i))

        copies_for_book = []
        branch_id = b_ref.id if ref_only else b_eng.id
        for c_i in range(tot_c):
            status_copy = "issued" if (c_i == 0 and avail_c < tot_c) else "available"
            cp = BookCopy(
                book_id=bk.id,
                accession_number=f"ACC-2026-{acc_seq:04d}",
                barcode=f"BK{(idx * 100) + c_i + 1:08d}",
                branch_id=branch_id,
                rack_number=rack,
                shelf_number=shelf,
                condition_status="good",
                availability_status=status_copy,
                purchase_price=Decimal(price),
            )
            db.add(cp)
            copies_for_book.append(cp)
            acc_seq += 1
        created_copies_by_isbn[isbn13] = copies_for_book
    db.flush()

    now = datetime.now()
    cp_algo = created_copies_by_isbn["9780262046305"][0]
    cp_ddia = created_copies_by_isbn["9781449373320"][0]
    cp_os = created_copies_by_isbn["9781119800361"][0]
    cp_dl = created_copies_by_isbn["9780262035613"][0]

    iss1 = BookIssue(issue_number="ISS-2026-0001", copy_id=cp_algo.id, book_id=cp_algo.book_id, member_id=m_stu.id, issued_by=user_map["librarian"].id, issue_date=now - timedelta(days=20), due_date=now - timedelta(days=6), status="overdue")
    iss2 = BookIssue(issue_number="ISS-2026-0002", copy_id=cp_ddia.id, book_id=cp_ddia.book_id, member_id=m_fac.id, issued_by=user_map["librarian"].id, issue_date=now - timedelta(days=5), due_date=now + timedelta(days=40), status="issued")
    iss3 = BookIssue(issue_number="ISS-2026-0003", copy_id=cp_os.id, book_id=cp_os.book_id, member_id=m_stu3.id, issued_by=user_map["assistant"].id, issue_date=now - timedelta(days=4), due_date=now + timedelta(days=10), status="issued")
    iss4 = BookIssue(issue_number="ISS-2026-0004", copy_id=cp_dl.id, book_id=cp_dl.book_id, member_id=m_stu2.id, issued_by=user_map["librarian"].id, issue_date=now - timedelta(days=8), due_date=now + timedelta(days=6), status="issued")
    db.add_all([iss1, iss2, iss3, iss4])
    db.flush()

    db.add(Fine(fine_number="FIN-2026-0001", member_id=m_stu.id, issue_id=iss1.id, fine_type="overdue", amount=Decimal("12.00"), balance_amount=Decimal("12.00"), status="unpaid", reason="6 days overdue @ 2.00/day"))
    db.add(Reservation(reservation_number="RES-2026-0001", book_id=cp_ddia.book_id, member_id=m_pg.id, queue_position=1, status="waiting"))
    db.add(Reservation(reservation_number="RES-2026-0002", book_id=cp_dl.book_id, member_id=m_stu.id, queue_position=1, status="waiting"))

    sup1 = Supplier(code="SUP-001", name="Academic Book Distributors Pvt. Ltd.", contact_person="Suresh Malhotra", email="orders@academicbooks.in", phone="+91-11-4100-2200", gst_number="07AABCA1234F1Z5")
    sup2 = Supplier(code="SUP-002", name="Pearson & MIT Institutional Supply", contact_person="Ankita Bose", email="supply@pearsonindia.example", phone="+91-22-6100-4800", gst_number="27AABCP9988K1Z2")
    db.add_all([sup1, sup2])
    db.flush()

    pr1 = PurchaseRequest(request_number="PR-2026-001", requested_by=user_map["faculty1"].id, department_id=d_cse.id, title="Distributed Systems: Principles and Paradigms", author_names="Maarten van Steen, Andrew S. Tanenbaum", isbn="9789081540636", quantity=5, estimated_price=Decimal("1350.00"), status="approved", approved_by=user_map["libadmin"].id, approved_at=now)
    pr2 = PurchaseRequest(request_number="PR-2026-002", requested_by=user_map["faculty2"].id, department_id=d_ece.id, title="Digital Signal Processing", author_names="John G. Proakis, Dimitris G. Manolakis", isbn="9780131873742", quantity=4, estimated_price=Decimal("1420.00"), status="requested")
    db.add_all([pr1, pr2])
    db.flush()

    po1 = PurchaseOrder(po_number="PO-2026-001", request_id=pr1.id, supplier_id=sup1.id, library_id=lib.id, created_by=user_map["librarian"].id, approved_by=user_map["libadmin"].id, order_date=today - timedelta(days=15), total_amount=Decimal("6412.50"), budget_head="CSE Department Grant 2026", status="ordered")
    db.add(po1)
    db.flush()
    db.add(PurchaseOrderItem(po_id=po1.id, title="Distributed Systems: Principles and Paradigms", author_names="Maarten van Steen, Andrew S. Tanenbaum", isbn="9789081540636", quantity=5, unit_price=Decimal("1282.50"), total_price=Decimal("6412.50")))
    db.add(Invoice(invoice_number="INV-2026-001", po_id=po1.id, supplier_id=sup1.id, invoice_date=today - timedelta(days=2), subtotal=Decimal("6750.00"), discount_amount=Decimal("337.50"), total_amount=Decimal("6412.50"), payment_status="pending"))

    # Real Academic Journals with genuine ISSNs
    j1 = Journal(title="Communications of the ACM", issn="0001-0782", serial_type="journal", publisher_id=get_pub("ACM Press", "ACM").id, subject_id=s_dsa.id, category_id=c_cs.id, frequency="monthly", subscription_number="SUB-ACM-2026", subscription_start=date(2026, 1, 1), subscription_end=date(2026, 12, 31), annual_cost=Decimal("18500.00"), rack_location="PER-RACK-01")
    j2 = Journal(title="IEEE Transactions on Software Engineering", issn="0098-5589", serial_type="journal", publisher_id=get_pub("IEEE Computer Society", "IEEE").id, subject_id=s_dsa.id, category_id=c_cs.id, frequency="monthly", subscription_number="SUB-IEEE-2026", subscription_start=date(2026, 1, 1), subscription_end=date(2026, 12, 31), annual_cost=Decimal("24000.00"), rack_location="PER-RACK-02")
    j3 = Journal(title="Nature", issn="0028-0836", serial_type="journal", publisher_id=get_pub("Nature Portfolio", "NATR").id, subject_id=s_ai.id, category_id=c_ai.id, frequency="weekly", subscription_number="SUB-NAT-2026", subscription_start=date(2026, 1, 1), subscription_end=date(2026, 12, 31), annual_cost=Decimal("32000.00"), rack_location="PER-RACK-03")
    j4 = Journal(title="IEEE Spectrum", issn="0018-9235", serial_type="magazine", publisher_id=get_pub("IEEE", "IEEEM").id, subject_id=s_ece.id, category_id=c_ece.id, frequency="monthly", subscription_number="SUB-SPEC-2026", subscription_start=date(2026, 1, 1), subscription_end=date(2026, 12, 31), annual_cost=Decimal("9500.00"), rack_location="PER-RACK-04")
    db.add_all([j1, j2, j3, j4])
    db.flush()
    db.add_all([
        JournalIssue(journal_id=j1.id, volume="Vol. 69", issue_number="Issue 11", publication_date=date(2026, 11, 1), received_date=date(2026, 11, 9), barcode="JRN-ACM-6911", status="received"),
        JournalIssue(journal_id=j1.id, volume="Vol. 69", issue_number="Issue 12", publication_date=date(2026, 12, 1), barcode="JRN-ACM-6912", status="expected"),
        JournalIssue(journal_id=j2.id, volume="Vol. 52", issue_number="Issue 10", publication_date=date(2026, 10, 1), received_date=date(2026, 10, 14), barcode="JRN-IEEE-5210", status="received"),
        JournalIssue(journal_id=j3.id, volume="Vol. 635", issue_number="Issue 8040", publication_date=date(2026, 11, 20), received_date=date(2026, 11, 27), barcode="JRN-NAT-635", status="received"),
    ])

    # Real Open-Access Digital E-Books & Institutional Repositories
    db.add_all([
        DigitalResource(title="Open Data Structures (in Python)", subtitle="Open-Access Textbook", resource_type="ebook", author_names="Pat Morin", publisher_name="Athabasca University Press", publication_year=2021, category_id=c_cs.id, subject_id=s_dsa.id, external_url="https://opendatastructures.org/", license_type="open_access", allow_download=True, uploaded_by=user_map["librarian"].id),
        DigitalResource(title="Think Python: How to Think Like a Computer Scientist", subtitle="2nd Edition Open Access", resource_type="ebook", author_names="Allen B. Downey", publisher_name="Green Tea Press", publication_year=2015, category_id=c_cs.id, subject_id=s_dsa.id, external_url="https://greenteapress.com/wp/think-python-2e/", license_type="open_access", allow_download=True, uploaded_by=user_map["librarian"].id),
        DigitalResource(title="Deep Learning (Official Online Textbook)", subtitle="MIT Press Open Edition", resource_type="ebook", author_names="Ian Goodfellow, Yoshua Bengio, Aaron Courville", publisher_name="MIT Press", publication_year=2016, category_id=c_ai.id, subject_id=s_ai.id, external_url="https://www.deeplearningbook.org/", license_type="open_access", allow_download=False, uploaded_by=user_map["librarian"].id),
        DigitalResource(title="Operating Systems: Three Easy Pieces", subtitle="OSTEP Open Textbook", resource_type="ebook", author_names="Remzi H. Arpaci-Dusseau, Andrea C. Arpaci-Dusseau", publisher_name="University of Wisconsin-Madison", publication_year=2018, category_id=c_cs.id, subject_id=s_sys.id, external_url="https://pages.cs.wisc.edu/~remzi/OSTEP/", license_type="open_access", allow_download=True, uploaded_by=user_map["librarian"].id),
        DigitalResource(title="MIT OpenCourseWare: Introduction to Algorithms", subtitle="Video Lectures & Notes", resource_type="external_link", author_names="Erik Demaine, Charles Leiserson", publisher_name="MIT OCW", publication_year=2020, category_id=c_cs.id, subject_id=s_dsa.id, external_url="https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/", license_type="open_access", allow_download=False, uploaded_by=user_map["faculty1"].id),
    ])

    db.add(Notification(user_id=user_map["student1"].id, member_id=m_stu.id, notification_type="overdue", title="Overdue Book Alert", message="Your borrowed copy ACC-2026-0001 (Introduction to Algorithms) is overdue.", channel="in_app"))
    db.add(InventoryVerification(verification_code="INV-VER-2026-01", title="Q4 CS & AI Wing Stock Audit", library_id=lib.id, branch_id=b_eng.id, rack_filter="R-CS", conducted_by=user_map["assistant"].id, total_expected=18, total_verified=16, status="in_progress"))

    for key, val, grp, vtype, desc in [
        ("library_name", "Dr. S. R. Ranganathan Central Library", "general", "string", "Primary library display name"),
        ("currency_symbol", "INR", "finance", "string", "Default currency"),
        ("default_fine_per_day", "2.00", "fines", "float", "Default daily fine"),
        ("lost_book_multiplier", "1.5", "fines", "float", "Lost item replacement multiplier"),
        ("reservation_hold_hours", "48", "circulation", "int", "Reservation hold window"),
        ("require_user_approval", "true", "security", "bool", "Require admin approval for self-registration"),
    ]:
        if not db.query(LibrarySetting).filter(LibrarySetting.setting_key == key).first():
            db.add(LibrarySetting(setting_key=key, setting_value=val, setting_group=grp, value_type=vtype, description=desc))

    db.commit()
    return {
        "books_seeded": len(created_books),
        "copies_seeded": acc_seq - 1,
        "users_seeded": len(user_map),
        "members_seeded": 8,
    }
