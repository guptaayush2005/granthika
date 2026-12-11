-- ============================================================================
-- SMART e-GRANTHALAYA - Demo Institutional Seed Data
-- ============================================================================
USE smart_e_granthalaya;

-- 1. ROLES (7 Required Roles)
INSERT IGNORE INTO roles (id, code, name, description, is_system) VALUES
(1, 'super_admin', 'Super Admin', 'Full system administration, libraries, roles, audit logs, and settings', TRUE),
(2, 'library_admin', 'Library Admin', 'Institutional library administration, approvals, budgets, and reports', TRUE),
(3, 'librarian', 'Librarian', 'Complete cataloguing, circulation, procurement, serials, and inventory', TRUE),
(4, 'assistant_librarian', 'Assistant Librarian', 'Front-desk circulation, member assistance, stock verification', TRUE),
(5, 'faculty', 'Faculty', 'Search, borrow, renew, reserve, recommend books, digital library access', TRUE),
(6, 'student', 'Student', 'Search, borrow, renew, reserve, view fines, digital library access', TRUE),
(7, 'guest', 'Guest User', 'Public OPAC search, reading room access, limited digital previews', TRUE);

-- 2. PERMISSIONS
INSERT IGNORE INTO permissions (id, code, name, module, description) VALUES
(1, 'users.manage', 'Manage Users & Approvals', 'users', 'Create, edit, approve, and deactivate user accounts'),
(2, 'roles.manage', 'Manage Roles & Permissions', 'users', 'Configure role permissions'),
(3, 'books.read', 'View Catalogue', 'books', 'Browse and search book catalogue'),
(4, 'books.write', 'Manage Catalogue', 'books', 'Add, edit, delete books and copies'),
(5, 'members.read', 'View Members', 'members', 'View member directory and profiles'),
(6, 'members.write', 'Manage Members', 'members', 'Register, renew, suspend, and import members'),
(7, 'circulation.manage', 'Manage Circulation', 'circulation', 'Issue, return, renew books and manage reservations'),
(8, 'circulation.self', 'Self Portal Circulation', 'circulation', 'Renew and reserve own books'),
(9, 'fines.manage', 'Manage Fines & Waivers', 'fines', 'Record payments and waive fines'),
(10, 'fines.view_own', 'View Own Fines', 'fines', 'View personal fine balance and receipts'),
(11, 'acquisition.request', 'Request Book Purchase', 'acquisition', 'Submit book purchase requests'),
(12, 'acquisition.approve', 'Approve Acquisitions', 'acquisition', 'Approve purchase requests, POs, and invoices'),
(13, 'acquisition.manage', 'Manage Procurement', 'acquisition', 'Manage suppliers, POs, receiving, accessioning'),
(14, 'serials.manage', 'Manage Serials', 'serials', 'Manage journals, magazines, newspapers, and issues'),
(15, 'digital.read', 'Access Digital Library', 'digital', 'View and download authorized digital resources'),
(16, 'digital.manage', 'Manage Digital Library', 'digital', 'Upload and manage e-books and digital documents'),
(17, 'inventory.manage', 'Manage Inventory', 'inventory', 'Conduct physical stock verification and reconciliation'),
(18, 'reports.view', 'View Analytics & Reports', 'reports', 'Access institutional reports and exports'),
(19, 'audit.view', 'View Audit Logs', 'audit', 'Inspect system security and activity audit logs'),
(20, 'settings.manage', 'Manage Library Settings', 'settings', 'Configure fine rules, SMTP, and system settings');

-- Role-Permission Matrix
INSERT IGNORE INTO role_permissions (role_id, permission_id)
SELECT 1, id FROM permissions;

INSERT IGNORE INTO role_permissions (role_id, permission_id)
SELECT 2, id FROM permissions WHERE code NOT IN ('roles.manage');

INSERT IGNORE INTO role_permissions (role_id, permission_id)
SELECT 3, id FROM permissions WHERE code IN (
  'books.read','books.write','members.read','members.write','circulation.manage',
  'fines.manage','acquisition.request','acquisition.manage','serials.manage',
  'digital.read','digital.manage','inventory.manage','reports.view'
);

INSERT IGNORE INTO role_permissions (role_id, permission_id)
SELECT 4, id FROM permissions WHERE code IN (
  'books.read','books.write','members.read','members.write','circulation.manage',
  'fines.manage','serials.manage','digital.read','inventory.manage','reports.view'
);

INSERT IGNORE INTO role_permissions (role_id, permission_id)
SELECT 5, id FROM permissions WHERE code IN (
  'books.read','circulation.self','fines.view_own','acquisition.request','digital.read'
);

INSERT IGNORE INTO role_permissions (role_id, permission_id)
SELECT 6, id FROM permissions WHERE code IN (
  'books.read','circulation.self','fines.view_own','digital.read'
);

INSERT IGNORE INTO role_permissions (role_id, permission_id)
SELECT 7, id FROM permissions WHERE code IN ('books.read','digital.read');

-- 3. LIBRARIES, BRANCHES & DEPARTMENTS
INSERT IGNORE INTO libraries (id, code, name, institution_name, address, city, state, country, phone, email, website) VALUES
(1, 'CENT-LIB', 'Dr. S. R. Ranganathan Central Library', 'National Institute of Digital Governance & Technology', 'Knowledge Avenue, Sector 14', 'New Delhi', 'Delhi', 'India', '+91-11-2659-1000', 'library@nidgt.ac.in', 'https://library.nidgt.ac.in');

INSERT IGNORE INTO branches (id, library_id, code, name, location, phone, email) VALUES
(1, 1, 'MAIN', 'Main Central Wing', 'Academic Block A, Ground & 1st Floor', '+91-11-2659-1001', 'mainlib@nidgt.ac.in'),
(2, 1, 'ENG', 'Engineering & Computing Annex', 'Technology Tower, 2nd Floor', '+91-11-2659-1002', 'englib@nidgt.ac.in'),
(3, 1, 'REF', 'Archival & Reference Wing', 'Heritage Building, 1st Floor', '+91-11-2659-1003', 'reflib@nidgt.ac.in');

INSERT IGNORE INTO departments (id, library_id, code, name, head_name, email) VALUES
(1, 1, 'CSE', 'Computer Science & Engineering', 'Prof. Arvind Kulkarni', 'hod.cse@nidgt.ac.in'),
(2, 1, 'ECE', 'Electronics & Communication', 'Prof. Meera Iyer', 'hod.ece@nidgt.ac.in'),
(3, 1, 'LIS', 'Library & Information Science', 'Dr. R. K. Deshmukh', 'hod.lis@nidgt.ac.in'),
(4, 1, 'MGMT', 'Public Policy & Management', 'Prof. Sunita Menon', 'hod.mgmt@nidgt.ac.in'),
(5, 1, 'ADMIN', 'Central Administration', 'Sh. Rajeshwar Rao', 'admin@nidgt.ac.in');

-- 4. MEMBERSHIP CATEGORIES
INSERT IGNORE INTO membership_categories (id, code, name, max_books, loan_days, max_renewals, fine_per_day, max_fine_limit, reservation_limit, validity_months, description) VALUES
(1, 'UG_STUDENT', 'Undergraduate Student', 4, 14, 2, 2.00, 500.00, 3, 12, 'Standard undergraduate borrowing privileges'),
(2, 'PG_STUDENT', 'Postgraduate / Research Scholar', 6, 21, 3, 2.00, 750.00, 4, 24, 'Extended borrowing for M.Tech / PhD scholars'),
(3, 'FACULTY', 'Faculty Member', 12, 45, 4, 1.00, 1000.00, 5, 60, 'Academic teaching and research staff'),
(4, 'STAFF', 'Institutional Staff', 5, 21, 2, 2.00, 500.00, 2, 36, 'Administrative and technical staff'),
(5, 'GUEST', 'Guest / Visiting Scholar', 2, 7, 1, 5.00, 300.00, 1, 3, 'Temporary reading & limited borrowing privileges');

-- 5. USERS (7 Roles - Verified bcrypt hashes)
INSERT IGNORE INTO users (id, username, email, password_hash, full_name, phone, role_id, library_id, branch_id, department_id, is_active, is_approved, is_verified) VALUES
(1, 'superadmin', 'superadmin@granthalaya.edu', '$2b$12$s/zUZljKFAHzHZ9lkzOZ8uCNtQWtChMm7ehe1M9jYQgt1zmssXsoC', 'Vikramaditya Sen', '+91-9810000001', 1, 1, 1, 5, TRUE, TRUE, TRUE),
(2, 'libadmin', 'libadmin@granthalaya.edu', '$2b$12$vmd62GNgwTBtJPT1Mqxg4OlmmDBfh6I2v3cBc7p3/1EHH0zsdO6sG', 'Dr. Ananya Chatterjee', '+91-9810000002', 2, 1, 1, 3, TRUE, TRUE, TRUE),
(3, 'librarian', 'librarian@granthalaya.edu', '$2b$12$RuNgTjZthvRpdaJUk4rDKeIKHdh.4SJY.0ZlrSJqN.cRAH57k7clC', 'Raghavendra Nair', '+91-9810000003', 3, 1, 1, 3, TRUE, TRUE, TRUE),
(4, 'assistant', 'assistant@granthalaya.edu', '$2b$12$dka9A/vFriKG309mFkrtle9.5Yjcin.OJnPukgrBdOfb.CJ1kq5ly', 'Priya Verma', '+91-9810000004', 4, 1, 2, 3, TRUE, TRUE, TRUE),
(5, 'faculty1', 'sharma.faculty@granthalaya.edu', '$2b$12$DNP/r2AvBzuUOnmitN8RKecRazzwOJRruaT0PTw1C3NYi/zY09vq.', 'Prof. Siddharth Sharma', '+91-9810000005', 5, 1, 2, 1, TRUE, TRUE, TRUE),
(6, 'student1', 'aarav.student@granthalaya.edu', '$2b$12$xih4Ij7tpSbkmJmOCu6fBOQYoxC6lP43JohV/h7JOXIsAd0baAvO2', 'Aarav Patel', '+91-9810000006', 6, 1, 1, 1, TRUE, TRUE, TRUE),
(7, 'guest1', 'guest@granthalaya.edu', '$2b$12$xu4HHFIcKctSgYbUpwi7B.T7am4vDK/JEWJNKAVvKjIhhenYsw2/.', 'Dr. Elena Rostova (Visiting)', '+91-9810000007', 7, 1, 3, 4, TRUE, TRUE, TRUE);

-- 6. MEMBERS
INSERT IGNORE INTO members (id, user_id, member_code, barcode, category_id, library_id, branch_id, department_id, full_name, enrollment_number, course, designation, email, phone, address, issue_date, expiry_date, status) VALUES
(1, 5, 'MEM-FAC-0001', 'MBR000001', 3, 1, 2, 1, 'Prof. Siddharth Sharma', 'FAC-CSE-014', 'Computer Science', 'Associate Professor', 'sharma.faculty@granthalaya.edu', '+91-9810000005', 'Faculty Quarters B-12, Campus', DATE_SUB(CURDATE(), INTERVAL 180 DAY), DATE_ADD(CURDATE(), INTERVAL 1460 DAY), 'active'),
(2, 6, 'MEM-STU-0001', 'MBR000002', 1, 1, 1, 1, 'Aarav Patel', '2024CSE1042', 'B.Tech CSE', '3rd Year Student', 'aarav.student@granthalaya.edu', '+91-9810000006', 'Hostel Nilgiri Room 214', DATE_SUB(CURDATE(), INTERVAL 90 DAY), DATE_ADD(CURDATE(), INTERVAL 275 DAY), 'active'),
(3, 7, 'MEM-GST-0001', 'MBR000003', 5, 1, 3, 4, 'Dr. Elena Rostova (Visiting)', 'VIS-2026-09', 'Public Policy', 'Visiting Fellow', 'guest@granthalaya.edu', '+91-9810000007', 'International Guest House Suite 4', DATE_SUB(CURDATE(), INTERVAL 10 DAY), DATE_ADD(CURDATE(), INTERVAL 80 DAY), 'active'),
(4, NULL, 'MEM-STU-0002', 'MBR000004', 2, 1, 2, 2, 'Neha Krishnan', '2025ECE2018', 'M.Tech VLSI', 'PG Scholar', 'neha.krishnan@nidgt.ac.in', '+91-9810000012', 'Hostel Cauvery Room 108', DATE_SUB(CURDATE(), INTERVAL 60 DAY), DATE_ADD(CURDATE(), INTERVAL 670 DAY), 'active');

-- 7. AUTHORS, PUBLISHERS, CATEGORIES, SUBJECTS, CLASSIFICATIONS
INSERT IGNORE INTO authors (id, name, sort_name, nationality, birth_year) VALUES
(1, 'Thomas H. Cormen', 'Cormen, Thomas H.', 'American', 1956),
(2, 'Charles E. Leiserson', 'Leiserson, Charles E.', 'American', 1953),
(3, 'Robert C. Martin', 'Martin, Robert C.', 'American', 1952),
(4, 'Martin Kleppmann', 'Kleppmann, Martin', 'German', 1984),
(5, 'S. R. Ranganathan', 'Ranganathan, S. R.', 'Indian', 1892),
(6, 'Abraham Silberschatz', 'Silberschatz, Abraham', 'Israeli-American', 1952),
(7, 'Andrew S. Tanenbaum', 'Tanenbaum, Andrew S.', 'American', 1944),
(8, 'Stuart Russell', 'Russell, Stuart', 'British', 1962),
(9, 'Peter Norvig', 'Norvig, Peter', 'American', 1956),
(10, 'Amartya Sen', 'Sen, Amartya', 'Indian', 1933);

INSERT IGNORE INTO publishers (id, name, code, city, country) VALUES
(1, 'MIT Press', 'MITP', 'Cambridge', 'USA'),
(2, 'Pearson Education', 'PEAR', 'London', 'UK'),
(3, 'O''Reilly Media', 'ORLY', 'Sebastopol', 'USA'),
(4, 'McGraw-Hill Education', 'MGH', 'New York', 'USA'),
(5, 'Ess Ess Publications', 'ESS', 'New Delhi', 'India'),
(6, 'Penguin Random House', 'PRH', 'New Delhi', 'India');

INSERT IGNORE INTO categories (id, name, code, description) VALUES
(1, 'Computer Science', 'CS', 'Algorithms, Software Engineering, Systems, AI'),
(2, 'Library & Information Science', 'LIS', 'Classification, Cataloguing, Digital Libraries'),
(3, 'Electronics & VLSI', 'ECE', 'Digital Circuits, Signal Processing, Embedded Systems'),
(4, 'Economics & Public Policy', 'ECON', 'Development Economics, Governance, Public Administration'),
(5, 'Reference & Encyclopedias', 'REF', 'Handbooks, Dictionaries, Standard References');

INSERT IGNORE INTO subjects (id, name, code, authority_source) VALUES
(1, 'Data Structures & Algorithms', 'DSA', 'LCSH'),
(2, 'Database & Distributed Systems', 'DBMS', 'LCSH'),
(3, 'Software Architecture', 'SWE', 'LCSH'),
(4, 'Artificial Intelligence', 'AI', 'LCSH'),
(5, 'Library Classification Theory', 'LCT', 'LCSH'),
(6, 'Operating Systems & Networks', 'OSN', 'LCSH'),
(7, 'Public Policy & Economics', 'PPE', 'LCSH');

INSERT IGNORE INTO classifications (id, scheme, code, title, description) VALUES
(1, 'DDC', '005.1', 'Computer Programming & Algorithms', 'Dewey Decimal 005.1'),
(2, 'DDC', '005.74', 'Data Files and Databases', 'Dewey Decimal 005.74'),
(3, 'DDC', '006.3', 'Artificial Intelligence', 'Dewey Decimal 006.3'),
(4, 'DDC', '025.4', 'Subject Analysis and Control', 'Library Classification'),
(5, 'DDC', '005.43', 'Operating Systems', 'Systems Programming'),
(6, 'DDC', '330.1', 'Economic Systems & Theories', 'Economics'),
(7, 'UDC', '004.4', 'Software Engineering & Computing', 'Universal Decimal Classification');

-- 8. BOOKS & COPIES
INSERT IGNORE INTO books (id, isbn13, isbn10, title, subtitle, edition, publication_year, language, pages, price, publisher_id, category_id, subject_id, classification_id, ddc_number, udc_number, call_number, description, marc21_json, dublin_core_json, material_type, is_popular, is_reference_only, library_id, total_copies, available_copies, created_by) VALUES
(1, '9780262046305', '026204630X', 'Introduction to Algorithms', 'Comprehensive Guide to Algorithm Design & Analysis', '4th Edition', 2022, 'English', 1312, 1250.00, 1, 1, 1, 1, '005.1', '004.421', '005.1 COR', 'Standard graduate and undergraduate textbook on algorithms.', '{"020":{"a":"9780262046305"},"082":{"a":"005.1"},"100":{"a":"Cormen, Thomas H."},"245":{"a":"Introduction to Algorithms"}}', '{"title":"Introduction to Algorithms","creator":"Thomas H. Cormen","identifier":"9780262046305","language":"en"}', 'book', TRUE, FALSE, 1, 3, 2, 3),
(2, '9780132350884', '0132350882', 'Clean Code', 'A Handbook of Agile Software Craftsmanship', '1st Edition', 2008, 'English', 464, 899.00, 2, 1, 3, 1, '005.1', '004.41', '005.1 MAR', 'Practical principles for writing maintainable, clean software.', '{"020":{"a":"9780132350884"},"082":{"a":"005.1"},"100":{"a":"Martin, Robert C."},"245":{"a":"Clean Code"}}', '{"title":"Clean Code","creator":"Robert C. Martin","identifier":"9780132350884","language":"en"}', 'book', TRUE, FALSE, 1, 2, 2, 3),
(3, '9781449373320', '1449373321', 'Designing Data-Intensive Applications', 'The Big Ideas Behind Reliable, Scalable, and Maintainable Systems', '1st Edition', 2017, 'English', 616, 1450.00, 3, 1, 2, 2, '005.74', '004.65', '005.74 KLE', 'Deep dive into distributed databases, replication, consensus, and stream processing.', '{"020":{"a":"9781449373320"},"082":{"a":"005.74"},"100":{"a":"Kleppmann, Martin"},"245":{"a":"Designing Data-Intensive Applications"}}', '{"title":"Designing Data-Intensive Applications","creator":"Martin Kleppmann","identifier":"9781449373320","language":"en"}', 'book', TRUE, FALSE, 1, 2, 1, 3),
(4, '9788170001232', '8170001234', 'Five Laws of Library Science', 'Foundational Treatise on Library Organization', 'Reprint Edition', 2006, 'English', 449, 450.00, 5, 2, 5, 4, '025.4', '025.4', '025.4 RAN', 'Classic work by Dr. S. R. Ranganathan establishing the five laws of library science.', '{"020":{"a":"9788170001232"},"082":{"a":"025.4"},"100":{"a":"Ranganathan, S. R."},"245":{"a":"Five Laws of Library Science"}}', '{"title":"Five Laws of Library Science","creator":"S. R. Ranganathan","identifier":"9788170001232","language":"en"}', 'reference', FALSE, TRUE, 1, 2, 2, 3),
(5, '9781260597554', '1260597555', 'Database System Concepts', 'Relational Design, Transactions & Storage', '7th Edition', 2020, 'English', 1376, 1180.00, 4, 1, 2, 2, '005.74', '004.65', '005.74 SIL', 'Authoritative database management textbook.', '{"020":{"a":"9781260597554"},"082":{"a":"005.74"},"100":{"a":"Silberschatz, Abraham"},"245":{"a":"Database System Concepts"}}', '{"title":"Database System Concepts","creator":"Abraham Silberschatz","identifier":"9781260597554","language":"en"}', 'book', TRUE, FALSE, 1, 2, 2, 3),
(6, '9780134610993', '0134610997', 'Artificial Intelligence: A Modern Approach', 'Foundations of Intelligent Agents & Machine Learning', '4th Edition', 2021, 'English', 1136, 1599.00, 2, 1, 4, 3, '006.3', '004.8', '006.3 RUS', 'Definitive AI textbook covering search, logic, probabilistic reasoning, and deep learning.', '{"020":{"a":"9780134610993"},"082":{"a":"006.3"},"100":{"a":"Russell, Stuart"},"245":{"a":"Artificial Intelligence: A Modern Approach"}}', '{"title":"Artificial Intelligence: A Modern Approach","creator":"Stuart Russell","identifier":"9780134610993","language":"en"}', 'book', TRUE, FALSE, 1, 2, 2, 3),
(7, '9780143424239', '0143424238', 'The Argumentative Indian', 'Writings on Indian History, Culture and Identity', '1st Edition', 2005, 'English', 432, 599.00, 6, 4, 7, 6, '330.1', '330.1', '330.1 SEN', 'Essays on public reasoning, heterodoxy, and Indian intellectual traditions.', '{"020":{"a":"9780143424239"},"082":{"a":"330.1"},"100":{"a":"Sen, Amartya"},"245":{"a":"The Argumentative Indian"}}', '{"title":"The Argumentative Indian","creator":"Amartya Sen","identifier":"9780143424239","language":"en"}', 'book', FALSE, FALSE, 1, 2, 2, 3);

INSERT IGNORE INTO book_authors (book_id, author_id, role, author_order) VALUES
(1, 1, 'author', 1),
(1, 2, 'co_author', 2),
(2, 3, 'author', 1),
(3, 4, 'author', 1),
(4, 5, 'author', 1),
(5, 6, 'author', 1),
(6, 8, 'author', 1),
(6, 9, 'co_author', 2),
(7, 10, 'author', 1);

INSERT IGNORE INTO book_copies (id, book_id, accession_number, barcode, branch_id, rack_number, shelf_number, condition_status, availability_status, purchase_price, acquisition_source, acquired_date) VALUES
(1, 1, 'ACC-2026-0001', 'BK00000101', 2, 'R-CS-01', 'S-01', 'good', 'issued', 1250.00, 'Purchase', '2025-07-15'),
(2, 1, 'ACC-2026-0002', 'BK00000102', 2, 'R-CS-01', 'S-01', 'good', 'available', 1250.00, 'Purchase', '2025-07-15'),
(3, 1, 'ACC-2026-0003', 'BK00000103', 1, 'R-CS-01', 'S-02', 'good', 'available', 1250.00, 'Purchase', '2025-07-15'),
(4, 2, 'ACC-2026-0004', 'BK00000201', 2, 'R-CS-02', 'S-01', 'good', 'available', 899.00, 'Purchase', '2025-08-10'),
(5, 2, 'ACC-2026-0005', 'BK00000202', 2, 'R-CS-02', 'S-01', 'good', 'available', 899.00, 'Purchase', '2025-08-10'),
(6, 3, 'ACC-2026-0006', 'BK00000301', 2, 'R-CS-03', 'S-02', 'good', 'issued', 1450.00, 'Purchase', '2025-09-01'),
(7, 3, 'ACC-2026-0007', 'BK00000302', 2, 'R-CS-03', 'S-02', 'good', 'available', 1450.00, 'Purchase', '2025-09-01'),
(8, 4, 'ACC-2026-0008', 'BK00000401', 3, 'R-REF-01', 'S-01', 'good', 'available', 450.00, 'Donation', '2024-01-20'),
(9, 4, 'ACC-2026-0009', 'BK00000402', 3, 'R-REF-01', 'S-01', 'good', 'available', 450.00, 'Purchase', '2024-01-20'),
(10, 5, 'ACC-2026-0010', 'BK00000501', 2, 'R-CS-03', 'S-03', 'good', 'available', 1180.00, 'Purchase', '2025-10-05'),
(11, 5, 'ACC-2026-0011', 'BK00000502', 1, 'R-CS-03', 'S-03', 'good', 'available', 1180.00, 'Purchase', '2025-10-05'),
(12, 6, 'ACC-2026-0012', 'BK00000601', 2, 'R-AI-01', 'S-01', 'good', 'available', 1599.00, 'Purchase', '2025-11-12'),
(13, 6, 'ACC-2026-0013', 'BK00000602', 2, 'R-AI-01', 'S-01', 'good', 'available', 1599.00, 'Purchase', '2025-11-12'),
(14, 7, 'ACC-2026-0014', 'BK00000701', 1, 'R-GEN-04', 'S-02', 'good', 'available', 599.00, 'Purchase', '2026-01-18'),
(15, 7, 'ACC-2026-0015', 'BK00000702', 1, 'R-GEN-04', 'S-02', 'good', 'available', 599.00, 'Purchase', '2026-01-18');

-- 9. SUPPLIERS, PURCHASE REQUESTS, PURCHASE ORDERS & INVOICES
INSERT IGNORE INTO suppliers (id, code, name, contact_person, email, phone, address, gst_number, rating) VALUES
(1, 'SUP-001', 'Academic Book Distributors Pvt. Ltd.', 'Suresh Malhotra', 'orders@academicbooks.in', '+91-11-4100-2200', 'Ansari Road, Daryaganj, New Delhi', '07AABCA1234F1Z5', 4.85),
(2, 'SUP-002', 'Global Technical Press India', 'Kavita Joshi', 'sales@globaltechpress.in', '+91-22-2265-8900', 'Fort, Mumbai, Maharashtra', '27AABCG5678H1Z2', 4.70);

INSERT IGNORE INTO purchase_requests (id, request_number, requested_by, department_id, title, author_names, isbn, publisher_name, publication_year, edition, quantity, estimated_price, justification, status, approved_by, approved_at) VALUES
(1, 'PR-2026-001', 5, 1, 'Distributed Systems: Principles and Paradigms', 'Maarten van Steen, Andrew S. Tanenbaum', '9789081540636', 'Maarten van Steen', 2023, '4th Edition', 5, 1350.00, 'Core textbook for CS-402 Distributed Systems', 'approved', 2, NOW()),
(2, 'PR-2026-002', 5, 1, 'Hands-On Machine Learning with Scikit-Learn, Keras, and TensorFlow', 'Aurélien Géron', '9781098125974', 'O''Reilly Media', 2023, '3rd Edition', 4, 1650.00, 'Recommended for AI Lab', 'requested', NULL, NULL);

INSERT IGNORE INTO purchase_orders (id, po_number, request_id, supplier_id, library_id, created_by, approved_by, order_date, expected_delivery_date, quotation_ref, quotation_amount, total_amount, budget_head, status) VALUES
(1, 'PO-2026-001', 1, 1, 1, 3, 2, DATE_SUB(CURDATE(), INTERVAL 15 DAY), DATE_ADD(CURDATE(), INTERVAL 5 DAY), 'QTN-ABD-991', 6750.00, 6412.50, 'CSE Department Grant 2026', 'ordered');

INSERT IGNORE INTO purchase_order_items (id, po_id, title, author_names, isbn, quantity, received_quantity, unit_price, total_price, status) VALUES
(1, 1, 'Distributed Systems: Principles and Paradigms', 'Maarten van Steen, Andrew S. Tanenbaum', '9789081540636', 5, 0, 1282.50, 6412.50, 'pending');

INSERT IGNORE INTO invoices (id, invoice_number, po_id, supplier_id, invoice_date, due_date, subtotal, tax_amount, discount_amount, total_amount, payment_status) VALUES
(1, 'INV-2026-001', 1, 1, DATE_SUB(CURDATE(), INTERVAL 2 DAY), DATE_ADD(CURDATE(), INTERVAL 28 DAY), 6750.00, 0.00, 337.50, 6412.50, 'pending');

-- 10. CIRCULATION (ACTIVE ISSUES, OVERDUE SAMPLE, FINE, RESERVATION)
INSERT IGNORE INTO book_issues (id, issue_number, copy_id, book_id, member_id, issued_by, issue_date, due_date, renewal_count, status, remarks) VALUES
(1, 'ISS-2026-0001', 1, 1, 2, 3, DATE_SUB(NOW(), INTERVAL 20 DAY), DATE_SUB(NOW(), INTERVAL 6 DAY), 0, 'overdue', 'Student semester reference'),
(2, 'ISS-2026-0002', 6, 3, 1, 3, DATE_SUB(NOW(), INTERVAL 5 DAY), DATE_ADD(NOW(), INTERVAL 40 DAY), 0, 'issued', 'Faculty research loan');

INSERT IGNORE INTO fines (id, fine_number, member_id, issue_id, fine_type, amount, paid_amount, waived_amount, balance_amount, status, reason) VALUES
(1, 'FIN-2026-0001', 2, 1, 'overdue', 12.00, 0.00, 0.00, 12.00, 'unpaid', 'Accrued overdue fine (6 days @ 2.00/day) for Introduction to Algorithms');

INSERT IGNORE INTO reservations (id, reservation_number, book_id, member_id, queue_position, status, notes) VALUES
(1, 'RES-2026-0001', 3, 4, 1, 'waiting', 'Waiting for Designing Data-Intensive Applications');

-- 11. JOURNALS & JOURNAL ISSUES
INSERT IGNORE INTO journals (id, title, issn, serial_type, publisher_id, subject_id, category_id, frequency, subscription_number, subscription_start, subscription_end, annual_cost, language, rack_location, status) VALUES
(1, 'Communications of the ACM', '0001-0782', 'journal', 1, 1, 1, 'monthly', 'SUB-ACM-2026', '2026-01-01', '2026-12-31', 18500.00, 'English', 'PER-RACK-01', 'active'),
(2, 'IEEE Transactions on Knowledge and Data Engineering', '1041-4347', 'journal', 2, 2, 1, 'monthly', 'SUB-IEEE-2026', '2026-01-01', '2026-12-31', 34000.00, 'English', 'PER-RACK-02', 'active'),
(3, 'Economic & Political Weekly', '0012-9976', 'magazine', 6, 7, 4, 'weekly', 'SUB-EPW-2026', '2026-01-01', '2026-12-31', 6200.00, 'English', 'MAG-RACK-01', 'active');

INSERT IGNORE INTO journal_issues (id, journal_id, volume, issue_number, publication_date, received_date, barcode, status) VALUES
(1, 1, 'Vol. 69', 'Issue 10', '2026-10-01', '2026-10-08', 'JRN-ACM-6910', 'received'),
(2, 1, 'Vol. 69', 'Issue 11', '2026-11-01', '2026-11-09', 'JRN-ACM-6911', 'received'),
(3, 1, 'Vol. 69', 'Issue 12', '2026-12-01', NULL, 'JRN-ACM-6912', 'expected'),
(4, 2, 'Vol. 38', 'Issue 11', '2026-11-01', NULL, 'JRN-IEEE-3811', 'missing');

-- 12. DIGITAL LIBRARY
INSERT IGNORE INTO digital_resources (id, title, subtitle, resource_type, author_names, publisher_name, publication_year, isbn_issn, category_id, subject_id, external_url, license_type, allow_download, description, uploaded_by) VALUES
(1, 'Open Data Structures (in Python)', 'An Open-Access Textbook on Data Structures & Complexity', 'ebook', 'Pat Morin', 'Athabasca University Press', 2021, '9781927356388', 1, 1, 'https://opendatastructures.org/', 'open_access', TRUE, 'Freely licensed comprehensive textbook on data structures.', 3),
(2, 'NDLI National Digital Library Portal', 'Ministry of Education Digital Repository Link', 'external_link', 'IIT Kharagpur / MoE', 'NDLI India', 2026, NULL, 2, 5, 'https://ndl.iitkgp.ac.in/', 'open_access', FALSE, 'External federated national academic digital repository.', 2);

-- 13. NOTIFICATIONS & INVENTORY & AUDIT & SETTINGS
INSERT IGNORE INTO notifications (id, user_id, member_id, notification_type, title, message, channel, email_to, email_sent, is_read) VALUES
(1, 6, 2, 'overdue', 'Overdue Book Alert: Introduction to Algorithms', 'Your borrowed copy (ACC-2026-0001) is overdue by 6 days. Please return it promptly to avoid additional fines.', 'in_app', 'aarav.student@granthalaya.edu', FALSE, FALSE),
(2, 5, 1, 'purchase_approval', 'Purchase Request Approved', 'Your request PR-2026-001 for Distributed Systems has been approved and converted to PO-2026-001.', 'in_app', 'sharma.faculty@granthalaya.edu', FALSE, FALSE);

INSERT IGNORE INTO inventory_verifications (id, verification_code, title, library_id, branch_id, rack_filter, conducted_by, total_expected, total_verified, total_missing, total_damaged, status, notes) VALUES
(1, 'INV-VER-2026-01', 'Q4 Computer Science Wing Audit', 1, 2, 'R-CS', 4, 8, 6, 0, 0, 'in_progress', 'Ongoing annual stock verification');

INSERT IGNORE INTO library_settings (setting_key, setting_value, setting_group, value_type, description) VALUES
('library_name', 'Dr. S. R. Ranganathan Central Library', 'general', 'string', 'Primary institution library display name'),
('institution_name', 'National Institute of Digital Governance & Technology', 'general', 'string', 'Parent institution name'),
('currency_symbol', 'INR', 'finance', 'string', 'Default currency code for fines and procurement'),
('default_fine_per_day', '2.00', 'fines', 'float', 'Fallback daily overdue fine rate'),
('max_fine_limit', '500.00', 'fines', 'float', 'Default maximum fine cap per overdue transaction'),
('lost_book_multiplier', '1.5', 'fines', 'float', 'Replacement multiplier applied to book price for lost items'),
('reservation_hold_hours', '48', 'circulation', 'int', 'Hours a ready reservation is held before expiring'),
('require_user_approval', 'true', 'security', 'bool', 'Require admin approval for new self-registered users'),
('smtp_notifications_enabled', 'false', 'notifications', 'bool', 'Send transactional emails via SMTP');

INSERT IGNORE INTO audit_logs (user_id, username, role_code, action, module, entity_type, entity_id, status) VALUES
(1, 'superadmin', 'super_admin', 'SYSTEM_INITIALIZED', 'system', 'database', '1', 'success'),
(3, 'librarian', 'librarian', 'BOOK_ISSUED', 'circulation', 'book_issue', 'ISS-2026-0001', 'success');
