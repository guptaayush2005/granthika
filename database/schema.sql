-- ============================================================================
-- SMART e-GRANTHALAYA - Enterprise Library Automation & Management System
-- MySQL 8+ Normalized Relational Database Schema
-- Charset: utf8mb4 / Collation: utf8mb4_unicode_ci
-- ============================================================================

CREATE DATABASE IF NOT EXISTS smart_e_granthalaya
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE smart_e_granthalaya;

SET FOREIGN_KEY_CHECKS = 0;

-- ----------------------------------------------------------------------------
-- 1. ROLES & PERMISSIONS (RBAC)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS roles (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    description VARCHAR(255),
    is_system BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS permissions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(100) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    module VARCHAR(60) NOT NULL,
    description VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS role_permissions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    role_id BIGINT UNSIGNED NOT NULL,
    permission_id BIGINT UNSIGNED NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_role_permission (role_id, permission_id),
    CONSTRAINT fk_rp_role FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE,
    CONSTRAINT fk_rp_permission FOREIGN KEY (permission_id) REFERENCES permissions(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 2. INSTITUTIONAL STRUCTURE (LIBRARIES, BRANCHES, DEPARTMENTS)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS libraries (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(30) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    institution_name VARCHAR(200) NOT NULL,
    address TEXT,
    city VARCHAR(100),
    state VARCHAR(100),
    country VARCHAR(100) DEFAULT 'India',
    phone VARCHAR(30),
    email VARCHAR(150),
    website VARCHAR(200),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS branches (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    library_id BIGINT UNSIGNED NOT NULL,
    code VARCHAR(30) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    location VARCHAR(255),
    phone VARCHAR(30),
    email VARCHAR(150),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_branch_library FOREIGN KEY (library_id) REFERENCES libraries(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS departments (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    library_id BIGINT UNSIGNED NOT NULL,
    code VARCHAR(30) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    head_name VARCHAR(150),
    email VARCHAR(150),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_dept_library FOREIGN KEY (library_id) REFERENCES libraries(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 3. USERS & AUTHENTICATION
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(80) NOT NULL UNIQUE,
    email VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    phone VARCHAR(30),
    avatar_url VARCHAR(255),
    role_id BIGINT UNSIGNED NOT NULL,
    library_id BIGINT UNSIGNED NULL,
    branch_id BIGINT UNSIGNED NULL,
    department_id BIGINT UNSIGNED NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_approved BOOLEAN NOT NULL DEFAULT FALSE,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    last_login_at TIMESTAMP NULL,
    google_sub VARCHAR(255) NULL UNIQUE,
    auth_provider VARCHAR(30) NOT NULL DEFAULT 'local',
    is_permanent_active BOOLEAN NOT NULL DEFAULT TRUE,
    access_expires_at TIMESTAMP NULL,
    password_reset_token VARCHAR(255) NULL,
    password_reset_expires_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_role (role_id),
    INDEX idx_users_email (email),
    INDEX idx_users_approved (is_approved, is_active),
    CONSTRAINT fk_user_role FOREIGN KEY (role_id) REFERENCES roles(id),
    CONSTRAINT fk_user_library FOREIGN KEY (library_id) REFERENCES libraries(id) ON DELETE SET NULL,
    CONSTRAINT fk_user_branch FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE SET NULL,
    CONSTRAINT fk_user_dept FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 4. MEMBERSHIP CATEGORIES & MEMBERS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS membership_categories (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(40) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    max_books INT NOT NULL DEFAULT 3,
    loan_days INT NOT NULL DEFAULT 14,
    max_renewals INT NOT NULL DEFAULT 2,
    fine_per_day DECIMAL(10,2) NOT NULL DEFAULT 2.00,
    max_fine_limit DECIMAL(10,2) NOT NULL DEFAULT 500.00,
    reservation_limit INT NOT NULL DEFAULT 3,
    validity_months INT NOT NULL DEFAULT 12,
    description VARCHAR(255),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS members (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NULL UNIQUE,
    member_code VARCHAR(50) NOT NULL UNIQUE,
    barcode VARCHAR(64) NOT NULL UNIQUE,
    qr_code_path VARCHAR(255),
    category_id BIGINT UNSIGNED NOT NULL,
    library_id BIGINT UNSIGNED NULL,
    branch_id BIGINT UNSIGNED NULL,
    department_id BIGINT UNSIGNED NULL,
    full_name VARCHAR(150) NOT NULL,
    enrollment_number VARCHAR(80) NULL,
    course VARCHAR(120) NULL,
    designation VARCHAR(120) NULL,
    email VARCHAR(150) NOT NULL,
    phone VARCHAR(30),
    address TEXT,
    photo_url VARCHAR(255),
    issue_date DATE NOT NULL,
    expiry_date DATE NOT NULL,
    status ENUM('active','suspended','expired','cancelled','pending') NOT NULL DEFAULT 'active',
    max_books_override INT NULL,
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_members_name (full_name),
    INDEX idx_members_email (email),
    INDEX idx_members_enrollment (enrollment_number),
    INDEX idx_members_status (status),
    CONSTRAINT fk_member_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    CONSTRAINT fk_member_category FOREIGN KEY (category_id) REFERENCES membership_categories(id),
    CONSTRAINT fk_member_library FOREIGN KEY (library_id) REFERENCES libraries(id) ON DELETE SET NULL,
    CONSTRAINT fk_member_branch FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE SET NULL,
    CONSTRAINT fk_member_dept FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 5. CATALOGUING & AUTHORITY RECORDS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS authors (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    sort_name VARCHAR(200),
    orcid VARCHAR(50),
    nationality VARCHAR(80),
    birth_year INT NULL,
    bio TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_authors_name (name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS publishers (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(200) NOT NULL UNIQUE,
    code VARCHAR(40),
    city VARCHAR(100),
    country VARCHAR(100),
    website VARCHAR(200),
    email VARCHAR(150),
    phone VARCHAR(30),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS categories (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    code VARCHAR(40) NOT NULL UNIQUE,
    parent_id BIGINT UNSIGNED NULL,
    description VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_cat_parent FOREIGN KEY (parent_id) REFERENCES categories(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS subjects (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    code VARCHAR(50),
    authority_source VARCHAR(80) DEFAULT 'LCSH',
    description VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS classifications (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    scheme ENUM('DDC','UDC','LC') NOT NULL DEFAULT 'DDC',
    code VARCHAR(50) NOT NULL,
    title VARCHAR(200) NOT NULL,
    description VARCHAR(255),
    parent_code VARCHAR(50),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_class_scheme_code (scheme, code)
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 6. BOOKS & ITEM COPIES
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS books (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    isbn13 VARCHAR(20) NULL,
    isbn10 VARCHAR(20) NULL,
    issn VARCHAR(20) NULL,
    title VARCHAR(300) NOT NULL,
    subtitle VARCHAR(300),
    edition VARCHAR(80),
    publication_year INT NULL,
    language VARCHAR(60) NOT NULL DEFAULT 'English',
    pages INT NULL,
    price DECIMAL(10,2) DEFAULT 0.00,
    publisher_id BIGINT UNSIGNED NULL,
    category_id BIGINT UNSIGNED NULL,
    subject_id BIGINT UNSIGNED NULL,
    classification_id BIGINT UNSIGNED NULL,
    ddc_number VARCHAR(50),
    udc_number VARCHAR(50),
    call_number VARCHAR(80),
    cover_image_url VARCHAR(255),
    description TEXT,
    marc21_json JSON NULL,
    dublin_core_json JSON NULL,
    material_type ENUM('book','reference','thesis','ebook','audiovisual') NOT NULL DEFAULT 'book',
    is_popular BOOLEAN NOT NULL DEFAULT FALSE,
    is_reference_only BOOLEAN NOT NULL DEFAULT FALSE,
    library_id BIGINT UNSIGNED NULL,
    total_copies INT NOT NULL DEFAULT 0,
    available_copies INT NOT NULL DEFAULT 0,
    created_by BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_books_title (title(191)),
    INDEX idx_books_isbn13 (isbn13),
    INDEX idx_books_isbn10 (isbn10),
    INDEX idx_books_ddc (ddc_number),
    INDEX idx_books_call (call_number),
    INDEX idx_books_category (category_id),
    CONSTRAINT fk_book_publisher FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE SET NULL,
    CONSTRAINT fk_book_category FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL,
    CONSTRAINT fk_book_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL,
    CONSTRAINT fk_book_classification FOREIGN KEY (classification_id) REFERENCES classifications(id) ON DELETE SET NULL,
    CONSTRAINT fk_book_library FOREIGN KEY (library_id) REFERENCES libraries(id) ON DELETE SET NULL,
    CONSTRAINT fk_book_creator FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS book_authors (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    book_id BIGINT UNSIGNED NOT NULL,
    author_id BIGINT UNSIGNED NOT NULL,
    role ENUM('author','co_author','editor','translator') NOT NULL DEFAULT 'author',
    author_order INT NOT NULL DEFAULT 1,
    UNIQUE KEY uq_book_author_role (book_id, author_id, role),
    CONSTRAINT fk_ba_book FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
    CONSTRAINT fk_ba_author FOREIGN KEY (author_id) REFERENCES authors(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 7. ACQUISITION & PROCUREMENT (Referenced by book_copies via invoice_id)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS suppliers (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(40) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    contact_person VARCHAR(150),
    email VARCHAR(150),
    phone VARCHAR(30),
    address TEXT,
    gst_number VARCHAR(50),
    bank_details TEXT,
    rating DECIMAL(3,2) DEFAULT 5.00,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS purchase_requests (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    request_number VARCHAR(50) NOT NULL UNIQUE,
    requested_by BIGINT UNSIGNED NOT NULL,
    department_id BIGINT UNSIGNED NULL,
    title VARCHAR(300) NOT NULL,
    author_names VARCHAR(255),
    isbn VARCHAR(30),
    publisher_name VARCHAR(200),
    publication_year INT NULL,
    edition VARCHAR(60),
    quantity INT NOT NULL DEFAULT 1,
    estimated_price DECIMAL(10,2) DEFAULT 0.00,
    justification TEXT,
    status ENUM('requested','approved','rejected','ordered','received','accessioned') NOT NULL DEFAULT 'requested',
    approved_by BIGINT UNSIGNED NULL,
    approved_at TIMESTAMP NULL,
    rejection_reason VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_pr_status (status),
    CONSTRAINT fk_pr_user FOREIGN KEY (requested_by) REFERENCES users(id),
    CONSTRAINT fk_pr_dept FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL,
    CONSTRAINT fk_pr_approver FOREIGN KEY (approved_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS purchase_orders (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    po_number VARCHAR(50) NOT NULL UNIQUE,
    request_id BIGINT UNSIGNED NULL,
    supplier_id BIGINT UNSIGNED NOT NULL,
    library_id BIGINT UNSIGNED NULL,
    created_by BIGINT UNSIGNED NOT NULL,
    approved_by BIGINT UNSIGNED NULL,
    order_date DATE NOT NULL,
    expected_delivery_date DATE NULL,
    quotation_ref VARCHAR(100),
    quotation_amount DECIMAL(12,2) DEFAULT 0.00,
    total_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    budget_head VARCHAR(120) DEFAULT 'General Book Grant',
    status ENUM('draft','ordered','partially_received','received','accessioned','cancelled') NOT NULL DEFAULT 'ordered',
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_po_status (status),
    CONSTRAINT fk_po_request FOREIGN KEY (request_id) REFERENCES purchase_requests(id) ON DELETE SET NULL,
    CONSTRAINT fk_po_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers(id),
    CONSTRAINT fk_po_library FOREIGN KEY (library_id) REFERENCES libraries(id) ON DELETE SET NULL,
    CONSTRAINT fk_po_creator FOREIGN KEY (created_by) REFERENCES users(id),
    CONSTRAINT fk_po_approver FOREIGN KEY (approved_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS purchase_order_items (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    po_id BIGINT UNSIGNED NOT NULL,
    title VARCHAR(300) NOT NULL,
    author_names VARCHAR(255),
    isbn VARCHAR(30),
    quantity INT NOT NULL DEFAULT 1,
    received_quantity INT NOT NULL DEFAULT 0,
    unit_price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    total_price DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    book_id BIGINT UNSIGNED NULL,
    status ENUM('pending','received','accessioned') NOT NULL DEFAULT 'pending',
    CONSTRAINT fk_poi_po FOREIGN KEY (po_id) REFERENCES purchase_orders(id) ON DELETE CASCADE,
    CONSTRAINT fk_poi_book FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS invoices (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    invoice_number VARCHAR(60) NOT NULL UNIQUE,
    po_id BIGINT UNSIGNED NOT NULL,
    supplier_id BIGINT UNSIGNED NOT NULL,
    invoice_date DATE NOT NULL,
    due_date DATE NULL,
    subtotal DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    tax_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    total_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    payment_status ENUM('pending','approved','paid') NOT NULL DEFAULT 'pending',
    paid_at TIMESTAMP NULL,
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_inv_po FOREIGN KEY (po_id) REFERENCES purchase_orders(id),
    CONSTRAINT fk_inv_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS book_copies (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    book_id BIGINT UNSIGNED NOT NULL,
    accession_number VARCHAR(60) NOT NULL UNIQUE,
    barcode VARCHAR(64) NOT NULL UNIQUE,
    rfid_tag VARCHAR(80) NULL UNIQUE,
    branch_id BIGINT UNSIGNED NULL,
    rack_number VARCHAR(40),
    shelf_number VARCHAR(40),
    condition_status ENUM('good','fair','damaged','lost','withdrawn','under_repair') NOT NULL DEFAULT 'good',
    availability_status ENUM('available','issued','reserved','lost','damaged','withdrawn') NOT NULL DEFAULT 'available',
    purchase_price DECIMAL(10,2) DEFAULT 0.00,
    acquisition_source VARCHAR(120) DEFAULT 'Purchase',
    invoice_id BIGINT UNSIGNED NULL,
    acquired_date DATE NULL,
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_copies_book (book_id),
    INDEX idx_copies_avail (availability_status),
    INDEX idx_copies_rack (rack_number, shelf_number),
    CONSTRAINT fk_copy_book FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
    CONSTRAINT fk_copy_branch FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE SET NULL,
    CONSTRAINT fk_copy_invoice FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 8. CIRCULATION: ISSUES, RETURNS, RENEWALS, RESERVATIONS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS book_issues (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    issue_number VARCHAR(50) NOT NULL UNIQUE,
    copy_id BIGINT UNSIGNED NOT NULL,
    book_id BIGINT UNSIGNED NOT NULL,
    member_id BIGINT UNSIGNED NOT NULL,
    issued_by BIGINT UNSIGNED NOT NULL,
    issue_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    due_date DATETIME NOT NULL,
    return_date DATETIME NULL,
    renewal_count INT NOT NULL DEFAULT 0,
    status ENUM('issued','returned','overdue','lost') NOT NULL DEFAULT 'issued',
    remarks VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_issues_member (member_id, status),
    INDEX idx_issues_copy (copy_id, status),
    INDEX idx_issues_due (due_date, status),
    CONSTRAINT fk_issue_copy FOREIGN KEY (copy_id) REFERENCES book_copies(id),
    CONSTRAINT fk_issue_book FOREIGN KEY (book_id) REFERENCES books(id),
    CONSTRAINT fk_issue_member FOREIGN KEY (member_id) REFERENCES members(id),
    CONSTRAINT fk_issue_staff FOREIGN KEY (issued_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS book_returns (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    return_number VARCHAR(50) NOT NULL UNIQUE,
    issue_id BIGINT UNSIGNED NOT NULL,
    copy_id BIGINT UNSIGNED NOT NULL,
    member_id BIGINT UNSIGNED NOT NULL,
    returned_by BIGINT UNSIGNED NOT NULL,
    return_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    days_overdue INT NOT NULL DEFAULT 0,
    fine_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    condition_on_return ENUM('good','damaged','lost') NOT NULL DEFAULT 'good',
    damage_charge DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    notes VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_returns_member (member_id),
    CONSTRAINT fk_ret_issue FOREIGN KEY (issue_id) REFERENCES book_issues(id),
    CONSTRAINT fk_ret_copy FOREIGN KEY (copy_id) REFERENCES book_copies(id),
    CONSTRAINT fk_ret_member FOREIGN KEY (member_id) REFERENCES members(id),
    CONSTRAINT fk_ret_staff FOREIGN KEY (returned_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS renewals (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    issue_id BIGINT UNSIGNED NOT NULL,
    member_id BIGINT UNSIGNED NOT NULL,
    renewed_by BIGINT UNSIGNED NOT NULL,
    previous_due_date DATETIME NOT NULL,
    new_due_date DATETIME NOT NULL,
    renewal_number INT NOT NULL DEFAULT 1,
    renewed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    notes VARCHAR(255),
    CONSTRAINT fk_ren_issue FOREIGN KEY (issue_id) REFERENCES book_issues(id) ON DELETE CASCADE,
    CONSTRAINT fk_ren_member FOREIGN KEY (member_id) REFERENCES members(id),
    CONSTRAINT fk_ren_user FOREIGN KEY (renewed_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS reservations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    reservation_number VARCHAR(50) NOT NULL UNIQUE,
    book_id BIGINT UNSIGNED NOT NULL,
    member_id BIGINT UNSIGNED NOT NULL,
    copy_id BIGINT UNSIGNED NULL,
    queue_position INT NOT NULL DEFAULT 1,
    status ENUM('waiting','ready','fulfilled','cancelled','expired') NOT NULL DEFAULT 'waiting',
    reserved_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    notified_at TIMESTAMP NULL,
    expires_at TIMESTAMP NULL,
    fulfilled_at TIMESTAMP NULL,
    cancelled_at TIMESTAMP NULL,
    notes VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_res_book_status (book_id, status),
    INDEX idx_res_member_status (member_id, status),
    CONSTRAINT fk_res_book FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
    CONSTRAINT fk_res_member FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE CASCADE,
    CONSTRAINT fk_res_copy FOREIGN KEY (copy_id) REFERENCES book_copies(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 9. FINES & PAYMENTS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fines (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    fine_number VARCHAR(50) NOT NULL UNIQUE,
    member_id BIGINT UNSIGNED NOT NULL,
    issue_id BIGINT UNSIGNED NULL,
    return_id BIGINT UNSIGNED NULL,
    fine_type ENUM('overdue','damage','lost','membership','other') NOT NULL DEFAULT 'overdue',
    amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    paid_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    waived_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    balance_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    status ENUM('unpaid','partial','paid','waived') NOT NULL DEFAULT 'unpaid',
    reason VARCHAR(255),
    waived_by BIGINT UNSIGNED NULL,
    waiver_reason VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_fines_member_status (member_id, status),
    CONSTRAINT fk_fine_member FOREIGN KEY (member_id) REFERENCES members(id),
    CONSTRAINT fk_fine_issue FOREIGN KEY (issue_id) REFERENCES book_issues(id) ON DELETE SET NULL,
    CONSTRAINT fk_fine_return FOREIGN KEY (return_id) REFERENCES book_returns(id) ON DELETE SET NULL,
    CONSTRAINT fk_fine_waiver FOREIGN KEY (waived_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS fine_payments (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    receipt_number VARCHAR(50) NOT NULL UNIQUE,
    fine_id BIGINT UNSIGNED NOT NULL,
    member_id BIGINT UNSIGNED NOT NULL,
    collected_by BIGINT UNSIGNED NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    payment_method ENUM('cash','card','upi','online','bank_transfer') NOT NULL DEFAULT 'cash',
    transaction_ref VARCHAR(120),
    payment_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    notes VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_fp_fine FOREIGN KEY (fine_id) REFERENCES fines(id) ON DELETE CASCADE,
    CONSTRAINT fk_fp_member FOREIGN KEY (member_id) REFERENCES members(id),
    CONSTRAINT fk_fp_collector FOREIGN KEY (collected_by) REFERENCES users(id)
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 10. SERIALS MANAGEMENT (JOURNALS, MAGAZINES, NEWSPAPERS)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS journals (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    issn VARCHAR(30),
    serial_type ENUM('journal','magazine','newspaper') NOT NULL DEFAULT 'journal',
    publisher_id BIGINT UNSIGNED NULL,
    subject_id BIGINT UNSIGNED NULL,
    category_id BIGINT UNSIGNED NULL,
    frequency ENUM('daily','weekly','biweekly','monthly','quarterly','biannual','annual') NOT NULL DEFAULT 'monthly',
    subscription_number VARCHAR(80),
    subscription_start DATE NULL,
    subscription_end DATE NULL,
    annual_cost DECIMAL(10,2) DEFAULT 0.00,
    language VARCHAR(60) DEFAULT 'English',
    rack_location VARCHAR(80),
    status ENUM('active','expired','cancelled') NOT NULL DEFAULT 'active',
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_journals_issn (issn),
    CONSTRAINT fk_j_publisher FOREIGN KEY (publisher_id) REFERENCES publishers(id) ON DELETE SET NULL,
    CONSTRAINT fk_j_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL,
    CONSTRAINT fk_j_category FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS journal_issues (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    journal_id BIGINT UNSIGNED NOT NULL,
    volume VARCHAR(40),
    issue_number VARCHAR(40),
    publication_date DATE NULL,
    received_date DATE NULL,
    barcode VARCHAR(64) NULL UNIQUE,
    status ENUM('expected','received','missing','bound') NOT NULL DEFAULT 'expected',
    notes VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_ji_journal FOREIGN KEY (journal_id) REFERENCES journals(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 11. DIGITAL LIBRARY
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS digital_resources (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(300) NOT NULL,
    subtitle VARCHAR(300),
    resource_type ENUM('ebook','pdf','thesis','article','video','external_link') NOT NULL DEFAULT 'ebook',
    author_names VARCHAR(255),
    publisher_name VARCHAR(200),
    publication_year INT NULL,
    isbn_issn VARCHAR(30),
    category_id BIGINT UNSIGNED NULL,
    subject_id BIGINT UNSIGNED NULL,
    file_path VARCHAR(500),
    external_url VARCHAR(500),
    file_size_bytes BIGINT DEFAULT 0,
    mime_type VARCHAR(120),
    license_type ENUM('open_access','institutional_license','copyright_restricted','public_domain') NOT NULL DEFAULT 'institutional_license',
    allow_download BOOLEAN NOT NULL DEFAULT TRUE,
    access_roles VARCHAR(255) DEFAULT 'super_admin,library_admin,librarian,assistant_librarian,faculty,student',
    download_count INT NOT NULL DEFAULT 0,
    view_count INT NOT NULL DEFAULT 0,
    description TEXT,
    uploaded_by BIGINT UNSIGNED NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_dr_title (title(191)),
    CONSTRAINT fk_dr_cat FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL,
    CONSTRAINT fk_dr_subj FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL,
    CONSTRAINT fk_dr_uploader FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 12. NOTIFICATIONS, BARCODES, INVENTORY, AUDIT LOGS & SETTINGS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notifications (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NULL,
    member_id BIGINT UNSIGNED NULL,
    notification_type ENUM('issue','return','due_reminder','overdue','reservation','membership_expiry','fine','purchase_approval','system') NOT NULL DEFAULT 'system',
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    channel ENUM('in_app','email','both') NOT NULL DEFAULT 'in_app',
    email_to VARCHAR(150),
    email_sent BOOLEAN NOT NULL DEFAULT FALSE,
    email_error VARCHAR(255),
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    read_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_notif_user (user_id, is_read),
    CONSTRAINT fk_notif_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_notif_member FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS barcode_records (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code_value VARCHAR(100) NOT NULL UNIQUE,
    code_type ENUM('barcode','qr','rfid') NOT NULL DEFAULT 'barcode',
    entity_type ENUM('book_copy','member','journal_issue') NOT NULL,
    entity_id BIGINT UNSIGNED NOT NULL,
    image_path VARCHAR(255),
    rfid_uid VARCHAR(100) NULL,
    generated_by BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_barcode_entity (entity_type, entity_id),
    CONSTRAINT fk_bc_user FOREIGN KEY (generated_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inventory_verifications (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    verification_code VARCHAR(50) NOT NULL UNIQUE,
    title VARCHAR(200) NOT NULL,
    library_id BIGINT UNSIGNED NULL,
    branch_id BIGINT UNSIGNED NULL,
    rack_filter VARCHAR(60),
    conducted_by BIGINT UNSIGNED NOT NULL,
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    total_expected INT NOT NULL DEFAULT 0,
    total_verified INT NOT NULL DEFAULT 0,
    total_missing INT NOT NULL DEFAULT 0,
    total_damaged INT NOT NULL DEFAULT 0,
    status ENUM('in_progress','completed','reconciled') NOT NULL DEFAULT 'in_progress',
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_iv_lib FOREIGN KEY (library_id) REFERENCES libraries(id) ON DELETE SET NULL,
    CONSTRAINT fk_iv_branch FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE SET NULL,
    CONSTRAINT fk_iv_user FOREIGN KEY (conducted_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inventory_verification_items (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    verification_id BIGINT UNSIGNED NOT NULL,
    copy_id BIGINT UNSIGNED NOT NULL,
    expected_status VARCHAR(40) NOT NULL,
    found_status ENUM('found','missing','damaged','lost','withdrawn') NOT NULL DEFAULT 'missing',
    scanned_barcode VARCHAR(64),
    verified_by BIGINT UNSIGNED NULL,
    verified_at TIMESTAMP NULL,
    notes VARCHAR(255),
    UNIQUE KEY uq_ivi_ver_copy (verification_id, copy_id),
    CONSTRAINT fk_ivi_ver FOREIGN KEY (verification_id) REFERENCES inventory_verifications(id) ON DELETE CASCADE,
    CONSTRAINT fk_ivi_copy FOREIGN KEY (copy_id) REFERENCES book_copies(id) ON DELETE CASCADE,
    CONSTRAINT fk_ivi_user FOREIGN KEY (verified_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NULL,
    username VARCHAR(80),
    role_code VARCHAR(50),
    action VARCHAR(100) NOT NULL,
    module VARCHAR(80) NOT NULL,
    entity_type VARCHAR(80),
    entity_id VARCHAR(80),
    details_json JSON NULL,
    ip_address VARCHAR(64),
    user_agent VARCHAR(255),
    status ENUM('success','failure') NOT NULL DEFAULT 'success',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_user (user_id),
    INDEX idx_audit_module (module, action),
    INDEX idx_audit_created (created_at),
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS library_settings (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    setting_key VARCHAR(100) NOT NULL UNIQUE,
    setting_value TEXT NOT NULL,
    setting_group VARCHAR(60) NOT NULL DEFAULT 'general',
    value_type ENUM('string','int','float','bool','json') NOT NULL DEFAULT 'string',
    description VARCHAR(255),
    updated_by BIGINT UNSIGNED NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_ls_user FOREIGN KEY (updated_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS book_donations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    donation_number VARCHAR(50) NOT NULL UNIQUE,
    donor_user_id BIGINT UNSIGNED NOT NULL,
    member_id BIGINT UNSIGNED NULL,
    title VARCHAR(300) NOT NULL,
    author_names VARCHAR(255),
    isbn VARCHAR(30),
    publisher_name VARCHAR(200),
    publication_year INT NULL,
    book_condition ENUM('new','good','fair') NOT NULL DEFAULT 'good',
    quantity INT NOT NULL DEFAULT 1,
    notes TEXT,
    status ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
    reviewed_by BIGINT UNSIGNED NULL,
    reviewed_at TIMESTAMP NULL,
    review_notes VARCHAR(255),
    created_book_id BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_don_user (donor_user_id),
    INDEX idx_don_status (status),
    CONSTRAINT fk_don_user FOREIGN KEY (donor_user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_don_member FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE SET NULL,
    CONSTRAINT fk_don_reviewer FOREIGN KEY (reviewed_by) REFERENCES users(id) ON DELETE SET NULL,
    CONSTRAINT fk_don_book FOREIGN KEY (created_book_id) REFERENCES books(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS user_profiles (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL UNIQUE,
    roll_number VARCHAR(80),
    branch_name VARCHAR(120),
    academic_year VARCHAR(60),
    bio TEXT,
    preferred_language VARCHAR(40) NOT NULL DEFAULT 'English',
    interests VARCHAR(255),
    reading_goal_books INT NOT NULL DEFAULT 12,
    email_notifications BOOLEAN NOT NULL DEFAULT TRUE,
    show_reading_activity BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_up_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS otp_verifications (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NULL,
    email VARCHAR(150) NOT NULL,
    purpose ENUM('register','reset_password','login') NOT NULL DEFAULT 'register',
    otp_hash VARCHAR(255) NOT NULL,
    attempts INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 5,
    expires_at TIMESTAMP NOT NULL,
    resend_available_at TIMESTAMP NOT NULL,
    consumed_at TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_otp_email_purpose (email, purpose),
    CONSTRAINT fk_otp_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS reading_history (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    book_id BIGINT UNSIGNED NULL,
    digital_resource_id BIGINT UNSIGNED NULL,
    title VARCHAR(300) NOT NULL,
    author_names VARCHAR(255),
    progress_percent INT NOT NULL DEFAULT 0,
    status ENUM('reading','completed','borrowed') NOT NULL DEFAULT 'reading',
    notes TEXT,
    last_read_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_rh_user_last_read (user_id, last_read_at),
    CONSTRAINT fk_rh_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_rh_book FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE SET NULL,
    CONSTRAINT fk_rh_digital FOREIGN KEY (digital_resource_id) REFERENCES digital_resources(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS saved_books (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    book_id BIGINT UNSIGNED NULL,
    digital_resource_id BIGINT UNSIGNED NULL,
    title VARCHAR(300) NOT NULL,
    author_names VARCHAR(255),
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_saved_user_book (user_id, book_id),
    UNIQUE KEY uq_saved_user_digital (user_id, digital_resource_id),
    INDEX idx_sb_user (user_id),
    CONSTRAINT fk_sb_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_sb_book FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
    CONSTRAINT fk_sb_digital FOREIGN KEY (digital_resource_id) REFERENCES digital_resources(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS user_sessions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    session_id VARCHAR(64) NOT NULL UNIQUE,
    user_id BIGINT UNSIGNED NOT NULL,
    refresh_token_hash VARCHAR(128) NOT NULL,
    user_agent VARCHAR(255) NULL,
    ip_address VARCHAR(64) NULL,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    revoked_reason VARCHAR(60) NULL,
    revoked_by BIGINT UNSIGNED NULL,
    revoked_at DATETIME NULL,
    last_seen_at DATETIME NULL,
    expires_at DATETIME NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_us_user_revoked (user_id, is_revoked),
    CONSTRAINT fk_us_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_us_revoked_by FOREIGN KEY (revoked_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

SET FOREIGN_KEY_CHECKS = 1;
