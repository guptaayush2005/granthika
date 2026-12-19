# GRANTHIKA (e-Granthakya) — Complete Project & Architecture Guide

> **Ye file poore project ka A-to-Z blueprint hai** — kya technology use hui hai, har folder/file kya karti hai, saari 42 database tables, 14 API routers, auth/OTP/Google OAuth/CSRF security, frontend portals, Android app, email relays, PDF/barcode/QR generation, APK CDN, deployment aur tests — sab kuch **exact code** ke basis par.

---

## 1. Project Overview

- **Project Name:** `GRANTHIKA` (Web) / `e-Granthakya` (Android App)
- **Inspiration:** NIC e-Granthalaya Enterprise Library Automation & Management System
- **Kya karta hai:** Ek poora institutional + personal digital library system jisme:
  - Public OPAC book search (bina login ke)
  - 7-role RBAC portals (Super Admin, Library Admin, Librarian, Assistant Librarian, Faculty, Student, Guest)
  - Book catalogue (MARC21 + Dublin Core JSON, DDC/UDC/LC classification, copies, rack/shelf, reference-only mode)
  - Membership management (digital ID cards with QR + Code128 barcode + PDF, bulk CSV/Excel import)
  - Circulation desk (Issue, Return, Renew, Reserve queue, automatic overdue fine calculation, waivers, receipts)
  - Book Donations workflow (Student/Faculty donate kare -> Staff approve/reject -> Catalogue mein add)
  - Acquisitions & Procurement (`REQUEST -> APPROVAL -> ORDER -> RECEIVE -> ACCESSION -> INVOICE -> PAY`)
  - Serials management (Journals, Magazines, Newspapers with ISSN & issues)
  - Digital Library (E-books, PDFs, Theses, External Open-Access links, licensing & download control)
  - Inventory & Stock Verification (Barcode/QR/RFID scan & rack audit reconciliation)
  - Personal Library (per-user isolated Profile, Saved Books, Reading History, Reading Goal)
  - Auth & Security (Local JWT, 6-digit Email OTP, Google OAuth 2.0, CSRF protection, 24h trial validity + Admin activation timeline, Audit logs, Rate limiting)
  - Analytics & Institutional Reports (Chart.js KPIs + 7 reports exported in JSON / CSV / Excel / PDF)
  - WhatsApp alert shortcuts (`wa.me`) for overdue books & fines
  - Android App (`com.egranthakya.app`) wrapping the live site with native splash, offline detection, downloads & file chooser

---

## 2. Complete Tech Stack

### Backend (`backend/requirements.txt`)
| Technology / Package | Version | Kaam (Purpose) |
|---|---|---|
| Python | `3.12+` (`Dockerfile` uses `python:3.12-slim`) | Core backend language |
| `fastapi` | `>=0.115.0` | High-performance async REST API + static file server |
| `uvicorn[standard]` | `>=0.32.0` | ASGI server (runs `app.main:app`) |
| `sqlalchemy` | `>=2.0.36` | ORM (2.x DeclarativeBase & `Mapped` style) |
| `alembic` | `>=1.14.0` | Database schema migrations |
| `pymysql` | `>=1.1.1` | Pure-Python MySQL / TiDB Cloud driver |
| `cryptography` | `>=43.0.0` | TLS/SSL & caching_sha2_password support for MySQL/TiDB |
| `certifi` | `>=2024.0.0` | CA certificate bundle for cloud MySQL TLS verification |
| `pydantic` / `pydantic-settings` | `>=2.10.0` / `>=2.6.0` | Request/response validation & `.env` settings loader |
| `email-validator` | `>=2.2.0` | Email format validation in Pydantic schemas |
| `PyJWT` | `>=2.10.0` | HS256 JWT access, refresh, OAuth state & exchange tokens |
| `bcrypt` | `>=4.2.0` | Password hashing (`rounds=12`) |
| `python-multipart` | `>=0.0.17` | File uploads (`UploadFile` / FormData) |
| `python-dotenv` | `>=1.0.1` | `.env` loading support |
| `pandas` | `>=2.2.3` | Bulk CSV/Excel import & report DataFrames |
| `openpyxl` | `>=3.1.5` | Excel `.xlsx` read/write engine |
| `reportlab` | `>=4.2.5` | PDF generation (reports, issue/fine receipts, ID cards) |
| `qrcode[pil]` | `>=8.0` | QR Code PNG generation (Navy `#0A192F` branded) |
| `python-barcode[images]` | `>=0.15.1` | Code128 barcode PNG generation |
| `pillow` | `>=11.0.0` | Image processing backend for QR/Barcode |
| `httpx` | `>=0.27.2` | Async/sync HTTP client (Google OAuth, Brevo API, Email webhook, APK proxy) |
| `pytest` | `>=8.3.0` | Automated E2E & security test suite |

### Frontend
| Technology | Source | Kaam |
|---|---|---|
| HTML5 / CSS3 | Custom (`frontend/css/styles.css`) | Responsive multi-portal UI (Deep Navy, Royal Blue, Gold theme + Light/Dark mode) |
| Vanilla JavaScript | ES6+ (`frontend/js/*.js`) | API client, session manager, DOM rendering, modals, camera scan |
| Font Awesome | `6.5.2` (cdnjs CDN) | Icons (`index.html`, `login.html`, `opac.html`) |
| Chart.js | `4.4.3` (jsDelivr CDN) | Dashboard analytics charts (`index.html` & staff portal) |

### Database
| Database | Usage |
|---|---|
| MySQL 8+ / TiDB Cloud | Production & local primary DB (`mysql+pymysql://`, auto-TLS for `tidbcloud.com`, `aivencloud.com`, `psdb.cloud`, `rds.amazonaws.com`, `azure.com`) |
| SQLite | Automated test suites (`test_auth_personal_library.py` etc. using `check_same_thread=False`) |

### Android App (`android-app/gradle/libs.versions.toml`)
| Technology | Version | Kaam |
|---|---|---|
| Kotlin | `2.3.20` | Android language |
| Android Gradle Plugin (AGP) | `9.0.1` | Build system |
| Compile / Target / Min SDK | `36` / `35` / `24` (Android 7.0+) | SDK levels (`build.gradle.kts`) |
| JVM Toolchain | Java `17` | Compilation target |
| Jetpack Compose BOM | `2026.03.01` | Modern declarative UI (Splash, Loader, Offline screen) |
| Material 3 | via Compose BOM | Native Material components |
| `androidx.core:core-ktx` | `1.18.0` | Android KTX helpers |
| `androidx.activity:activity-compose` | `1.13.0` | `ComponentActivity` + `setContent` + `enableEdgeToEdge` |
| `androidx.lifecycle:*` | `2.10.0` | Lifecycle & Compose integration |
| Android `WebView` + `DownloadManager` + `ConnectivityManager` | Android SDK | Live site wrapper, file downloads, uploads, real-time offline detection |
| JUnit / Coroutines Test / Espresso | `4.13.2` / `1.10.2` / `3.7.0` | Testing deps |

### Hosting & Distribution
- **Backend + Frontend Web:** Render.com (`render.yaml`, free tier, Python runtime) + Docker (`Dockerfile`) + Vercel serverless adapter (`vercel.json` -> `api/index.py`)
- **Cloud Database:** TiDB Cloud (MySQL-compatible with TLS via `certifi`)
- **Email Delivery (HTTPS Relays for Render free tier):** Brevo REST API (`api.brevo.com/v3/smtp/email`), or Google Apps Script / custom Webhook URL, or classic SMTP (`smtplib`)
- **Android APK Hosting:** GitHub `apk-releases` branch CDN (`https://github.com/guptaayush2005/granthika/raw/apk-releases/e-Granthakya-v1.0.0.apk`) with local temp caching & redirect fallback

---

## 3. High-Level System Architecture

```mermaid
flowchart TD
    subgraph Clients["Clients"]
        Web["Web Browser (HTML/CSS/JS/Chart.js)"]
        Android["Android App: e-Granthakya (Compose + WebView)"]
    end

    subgraph Edge["Server & Middleware (FastAPI / Uvicorn)"]
        CORS["CORSMiddleware"]
        RL["RateLimitMiddleware (Sliding Window per IP)"]
        Static["StaticFiles: /css, /js, /assets, /uploads"]
        APK["APK Endpoints: /api/app/android-info & /android-download"]
        Health["GET/HEAD /api/health"]
    end

    subgraph API["14 Modular API Routers"]
        R1["auth & personal_library"]
        R2["admin & notifications"]
        R3["books, members, donations"]
        R4["circulation, fines, reports"]
        R5["acquisitions, serials, digital, inventory"]
    end

    subgraph Services["Services & Security Utils"]
        Sec["security.py (bcrypt, JWT, HMAC-OTP, Upload Validator)"]
        Deps["deps.py (Bearer/Cookie + CSRF + RBAC + 24h Expiry)"]
        Svc["audit, barcode/qr, pdf (ReportLab), seed, notification"]
    end

    subgraph Data["Storage & External Integrations"]
        DB["MySQL 8+ / TiDB Cloud (42 Tables, TLS via certifi)"]
        FS["uploads/ (covers, digital, barcodes, qrcodes, receipts, imports)"]
        Email["Brevo API / Webhook / SMTP"]
        Google["Google OAuth 2.0 APIs"]
        GH["GitHub apk-releases CDN"]
    end

    Web --> CORS
    Android --> CORS
    CORS --> RL
    RL --> Static
    RL --> Health
    RL --> APK
    RL --> API
    API --> Deps
    Deps --> Sec
    API --> Svc
    Svc --> DB
    Svc --> FS
    Svc --> Email
    R1 --> Google
    APK --> GH
```

---

## 4. Complete Folder & File Structure (Every Tracked File)

```text
E GRANTHALYA/
├── render.yaml                       # Render.com Blueprint (build, start, healthCheck, envVars)
├── Dockerfile                        # Container build (python:3.12-slim, exposes 8000)
├── vercel.json                       # Vercel rewrite: /* -> /api/index
├── requirements.txt                  # Root pip pointer -> -r backend/requirements.txt
├── start_app.ps1                     # Windows one-step setup (.env, MySQL import, launch uvicorn)
├── .gitignore                        # Ignores .env, .venv, *.db, uploads/*, *.jks, keystore.properties
├── .dockerignore                     # Docker build context exclusions
├── README.md                         # Quick start guide & demo credentials
├── DEVELOPMENT_STATUS.md             # Module checklist snapshot
│
├── api/
│   └── index.py                      # Vercel serverless entry (adds backend/ to sys.path, imports app)
│
├── docs/
│   ├── DEPLOYMENT_GUIDE.md           # Alembic, production uvicorn, SMTP, mysqldump backup guide
│   └── PROJECT_COMPLETE_GUIDE.md     # (Ye complete guide file)
│
├── database/
│   ├── schema.sql                    # Full MySQL DDL (42 CREATE TABLE statements)
│   └── seed.sql                      # SQL seed script for initial MySQL setup
│
├── backend/
│   ├── requirements.txt              # All Python dependencies (22 packages)
│   ├── .env.example                  # All environment variables template (no secrets)
│   ├── alembic.ini                   # Alembic migration config
│   ├── alembic/
│   │   ├── env.py                    # Migration runner config
│   │   ├── script.py.mako            # Migration template
│   │   └── versions/
│   │       ├── 20261218_0002_auth_otp_oauth_personal_library.py
│   │       ├── 20261218_0003_user_24h_access_and_activation.py
│   │       └── 20261218_0004_user_academic_fields.py
│   └── app/
│       ├── main.py                   # FastAPI app, lifespan sync/seed, CORS, RateLimit, routers, APK, static UI
│       ├── config.py                 # Pydantic Settings loader & DB URL / upload path helpers
│       ├── database.py               # SQLAlchemy engine, TiDB SSL normalization, SessionLocal, check_db_connection
│       ├── middleware/
│       │   └── rate_limiter.py       # In-memory sliding-window IP rate limiter (120 req / 60s default)
│       ├── utils/
│       │   ├── security.py           # bcrypt, JWT, HMAC-SHA256 OTP, codes, sanitized file upload
│       │   └── deps.py               # Bearer/Cookie auth, CSRF validation, 24h expiry, RBAC checkers
│       ├── models/                   # SQLAlchemy 2.x ORM models (42 tables total)
│       │   ├── core.py               # 9 tables: roles, permissions, role_permissions, libraries, branches, departments, users, audit_logs, library_settings
│       │   ├── catalog.py            # 8 tables: authors, publishers, categories, subjects, classifications, books, book_authors, book_copies
│       │   ├── membership.py         # 2 tables: membership_categories, members
│       │   ├── circulation.py        # 6 tables: book_issues, book_returns, renewals, reservations, fines, fine_payments
│       │   ├── operations.py         # 13 tables: suppliers, purchase_requests, purchase_orders, purchase_order_items, invoices, journals, journal_issues, digital_resources, notifications, barcode_records, inventory_verifications, inventory_verification_items, book_donations
│       │   └── personal.py           # 4 tables: user_profiles, otp_verifications, reading_history, saved_books
│       ├── schemas/                  # Pydantic v2 validation schemas (41 classes)
│       │   ├── auth.py               # Login, Register, OTP, Reset, GoogleExchange, Profile, Admin, TokenResponse
│       │   ├── catalog.py            # Book & Copy Create/Update
│       │   ├── circulation.py        # Issue, Return, Renew, Reservation, Fine Pay/Waive
│       │   ├── membership.py         # Member Create/Update
│       │   ├── operations.py         # Supplier, PR, PO, Invoice, Journal, Inventory, Setting
│       │   └── personal.py           # PersonalProfile, SaveBook, ReadingHistory
│       ├── services/
│       │   ├── audit_service.py      # Writes AuditLog entries with IP, user-agent, role, details_json
│       │   ├── barcode_service.py    # Code128 barcode & Navy QR PNG generator + BarcodeRecord sync
│       │   ├── notification_service.py # Multi-channel email (Brevo API -> Webhook -> SMTP) + DB Notification
│       │   ├── pdf_service.py        # ReportLab branded A4 table PDF & receipt PDF builder
│       │   └── seed_service.py       # Idempotent Open Library real books, 10 users, clean reset, batched flushes
│       └── routers/                  # 14 FastAPI routers (~90+ endpoints)
│           ├── auth.py               # Login, Register, OTP, Refresh, Logout, Reset, Google OAuth, Me, Profile
│           ├── admin.py              # Users, Roles/Perms, 24h Activation Timeline, Org, Audit, Settings, Clean Reset, Seed Fresh
│           ├── books.py              # Public OPAC, Book/Copy CRUD, Duplicate ISBN, Cover Upload, Bulk Import, Scan
│           ├── members.py            # Member CRUD, Renew, Status, Card JSON/PDF, History, Bulk Import
│           ├── circulation.py        # Lookups, Overdue, My Fine Timeline, Issue, Return, Renew, Receipt PDF, Reservations
│           ├── fines.py              # Fines list, Pay, Waive, Payment Receipt PDF
│           ├── donations.py          # Donate Book, List, Approve/Reject decision
│           ├── acquisitions.py       # Suppliers, Requests, Decisions, Orders, Receive, Accession, Invoices, Pay
│           ├── serials.py            # Journals/Magazines CRUD, Issues, Status update
│           ├── digital.py            # Digital library list, upload, licensed download
│           ├── inventory.py          # Barcode/RFID scan, generate copy label, Audits/Verifications, Reconcile, Rack summary
│           ├── notifications.py      # List, mark read, mark all read, dispatch reminders
│           ├── personal_library.py   # User-isolated Profile, Dashboard, My Books, Saved Books, Reading History
│           └── reports.py            # Dashboard KPIs/charts + 7 reports (JSON/CSV/Excel/PDF)
│
├── frontend/
│   ├── index.html                    # Landing & Gateway page (with Chart.js & APK button)
│   ├── login.html                    # Sign In, Self-Registration, OTP Verification, Google OAuth, Forgot/Reset Password
│   ├── opac.html                     # Public OPAC catalogue search (no login required)
│   ├── admin/index.html              # Super Admin & Library Admin portal
│   ├── librarian/index.html          # Librarian & Assistant Librarian portal
│   ├── faculty/index.html            # Faculty portal
│   ├── student/index.html            # Student portal
│   ├── assets/granthika-logo.jpg     # Brand logo
│   ├── css/styles.css                # Full design system (Light/Dark CSS variables, responsive sidebar, cards, modals, badges)
│   └── js/
│       ├── api.js                    # API_BASE auto-detect, AuthStore (localStorage), CSRF header, auto token refresh, file downloads
│       ├── ui.js                     # Theme toggle, toast stack, XSS escape, date/INR formatters, status badges, modal, notifications, profile modal, APK meta loader
│       ├── opac.js                   # Public OPAC highlights, search, book cards, detail modal, save/reserve triggers
│       ├── portal-member.js          # Student & Faculty portal modules (Dashboard, Fine Timeline, Catalogue, Profile, Saved, History, Settings, Issued, Reservations, Fines, Digital, ID Card, Donate, Recommendations)
│       └── portal-staff.js           # Admin & Librarian portal modules (Dashboard + Chart.js, Issue/Return/Circulation Desks, Books + Camera Scan + Bulk Import, Donations, Members + Bulk Import, Fines, Acquisitions, Serials, Digital, Inventory Audits, Reports, Users + Activation Timeline, Audit Logs, Settings + Reset/Seed, WhatsApp alerts)
│
├── android-app/
│   ├── README.md                     # App build, signing & ADB install instructions
│   ├── build.gradle.kts              # Root Gradle config
│   ├── settings.gradle.kts           # Module settings
│   ├── gradle.properties             # Gradle flags
│   ├── gradlew / gradlew.bat         # Gradle wrapper
│   ├── keystore.properties.example   # Signing template (real keystore.properties is gitignored)
│   ├── gradle/libs.versions.toml     # Centralized dependency versions
│   └── app/
│       ├── build.gradle.kts          # App config (applicationId, SDKs, release signing from keystore/env, Compose deps)
│       └── src/main/
│           ├── AndroidManifest.xml   # Permissions (INTERNET, ACCESS_NETWORK_STATE), usesCleartextTraffic=false, singleTask MainActivity
│           ├── kotlin/com/egranthakya/app/
│           │   ├── MainActivity.kt   # Complete Compose + WebView app (splash, connectivity, downloads, file chooser, external links, back nav)
│           │   └── ui/theme/         # Color.kt, Theme.kt, Type.kt
│           └── res/                  # Splash logo, adaptive launcher icons (mdpi..xxxhdpi), strings, themes, backup XML
│
└── tests/
    ├── test_api_e2e.py               # 7 end-to-end API tests covering full LMS workflows
    ├── test_auth_personal_library.py # 9 tests covering OTP, CSRF, OAuth, isolation, 24h trial, clean reset, APK endpoints
    └── test_mysql_connection.py      # Standalone MySQL connectivity & table verification script
```

---

## 5. Deep Dive — Har Layer Kaise Kaam Karta Hai

### 5.1 Configuration & Database Engine (`config.py`, `database.py`)
1. **`config.py` (`Settings`)**:
   - `pydantic_settings.BaseSettings` use karke `backend/.env` aur OS env variables load karta hai.
   - `sqlalchemy_database_url` property:
     - Agar `DATABASE_URL` diya ho to `mysql://` ko auto-convert karta hai `mysql+pymysql://` mein aur `charset=utf8mb4` append karta hai.
     - Warna `DB_USER`, `DB_PASSWORD` (`quote_plus` encoded), `DB_HOST`, `DB_PORT`, `DB_NAME` se URL banata hai.
   - `upload_path` property:
     - Agar `VERCEL` env variable ho to `/tmp/granthika_uploads` use karta hai (serverless writable temp dir).
     - Warna `UPLOAD_DIR` resolve karta hai aur folder create kar deta hai.
2. **`database.py` (`_normalize_mysql_ssl` & `_build_engine`)**:
   - Cloud MySQL providers (`tidbcloud.com`, `aivencloud.com`, `psdb.cloud`, `rds.amazonaws.com`, `azure.com`) detect karke unsupported query params (`ssl-mode`, `ssl_mode`, `sslmode`) hata deta hai aur `connect_args={"ssl": {"ca": certifi.where()}}` lagata hai.
   - MySQL pooling: `pool_pre_ping=True`, `pool_size=10`, `max_overflow=20`, `pool_recycle=1800`.
   - SQLite ke liye `check_same_thread=False`.
   - `transaction_scope(db)` context manager auto `commit()`/`rollback()` karta hai.
   - `check_db_connection()` `SELECT 1` chala kar `{connected, dialect, error}` return karta hai.

### 5.2 App Startup, Middleware & Static Serving (`main.py`, `rate_limiter.py`)
1. **`lifespan(app)`**:
   - Startup par `check_db_connection()` chalata hai.
   - Connected hone par:
     1. `_sync_mysql_auth_and_personal_tables()`: TiDB/MySQL compatibility ke liye `users.id` signedness (`BIGINT` vs `BIGINT UNSIGNED`) check karke non-destructively missing columns (`google_sub`, `auth_provider`, `is_permanent_active`, `access_expires_at`, `roll_number`, `branch_name`, `academic_year`), `uq_users_google_sub` unique index, aur `book_donations`, `user_profiles`, `otp_verifications`, `reading_history`, `saved_books` tables create karta hai.
     2. `Base.metadata.create_all(bind=engine)`: saari ORM tables ensure karta hai.
     3. `ensure_seed_data(db)`: agar `Role` ya `User` empty ho to `seed_fresh_real_library_data()` run karta hai.
   - **Important note (Render deploy slow hone ki wajah):** `uvicorn` port `10000` tab tak bind nahi karta jab tak `lifespan()` khatam na ho, aur `database.py` mein PyMySQL `connect_timeout` / `read_timeout` / `write_timeout` explicitly set nahi hai.
2. **Middlewares**:
   - `CORSMiddleware`: `settings.cors_origin_list` (dev debug mein `"null"` origin allowed for `file://`).
   - `RateLimitMiddleware`: In-memory sliding-window per client IP (`deque` of `time.monotonic()` timestamps). Default: `120 requests / 60 seconds`. `/static`, `/uploads`, `/api/health` exempt hain. Limit cross hone par HTTP `429` return karta hai. Response mein `X-RateLimit-Limit` aur `X-RateLimit-Remaining` headers add karta hai.
3. **Static & SPA-style Serving**:
   - `/uploads` -> `settings.upload_path`
   - `/css`, `/js`, `/assets` -> `frontend/{sub}`
   - `/` -> `frontend/login.html`
   - `/{page_path:path}` -> matching file or `{dir}/index.html` or fallback `login.html` (`api/` aur `uploads/` chhod kar).
4. **Health & APK Endpoints**:
   - `GET/HEAD /api/health` -> DB status check karke `{status: "ok" | "degraded", app, database}` return karta hai.
   - `GET /api/app/android-info` -> APK metadata (`app_name`, `package_name`, `version`, `size_label`, `available`, `download_url`, `external_url`).
   - `GET /api/app/android-download` -> Pehle local APK check karta hai (`android-app/.../app-release.apk`, `frontend/assets/e-Granthakya.apk`, ya temp cache); nahi milne par `ANDROID_APK_DOWNLOAD_URL` (GitHub `apk-releases` CDN) se `httpx` ke through download karke temp folder mein cache karke `FileResponse` deta hai, ya fail hone par `302 Redirect` karta hai.

---

## 6. Security, Authentication, OTP, Google OAuth & RBAC

### 6.1 Passwords, JWT & Tokens (`utils/security.py`)
- **Passwords:** `bcrypt.hashpw` with `gensalt(rounds=12)`.
- **Access Token:** JWT `HS256`, `type: "access"`, default `60 min` expiry.
- **Refresh Token:** JWT `HS256`, `type: "refresh"`, default `7 days` expiry.
- **Ephemeral Tokens:** Signed short-lived JWTs for `oauth_state` (10 min) and `oauth_exchange` (2 min).
- **Reset Token:** `secrets.token_urlsafe(32)`.
- **6-Digit OTP:** `secrets.randbelow(10**6)` zero-padded, stored strictly as **HMAC-SHA256 hash** (keyed with `JWT_SECRET_KEY`, message `email:purpose:otp`), verified via constant-time `hmac.compare_digest`.
- **Codes:** `generate_code("MEM")` -> `MEM-YYMMDD-XXXXXX`.
- **Upload Validation (`save_validated_upload`):**
  - Sanitizes filename (`os.path.basename` + regex whitelist).
  - Strict extension allowlists:
    - Images: `.jpg .jpeg .png .webp .gif`
    - Docs: `.pdf .epub .txt .docx`
    - Imports: `.csv .xlsx .xls`
  - Empty file (`400`) & size limit check (`MAX_UPLOAD_SIZE_MB`, default `25 MB` -> `413`).
  - Prefix with 12-char random UUID hex.

### 6.2 Dual Auth (Bearer + HttpOnly Cookies) & CSRF (`utils/deps.py`)
1. Client **Bearer token** bhej sakta hai (`Authorization: Bearer <token>`), ya **HttpOnly cookie** (`eg_access_token`) automatically send hoti hai.
2. Jab **cookie** se mutating request (`POST`, `PUT`, `PATCH`, `DELETE`) aati hai:
   - Double-submit CSRF check hota hai: `eg_csrf_token` cookie (non-HttpOnly) **must match** `X-CSRF-Token` header via `secrets.compare_digest`. Mismatch -> `403 Forbidden`.
3. `get_current_user` checks in order:
   - Valid access JWT + User exists in DB
   - `is_active == True`
   - `is_verified == True` (email OTP verified)
   - `is_approved == True` (admin approved if required)
   - **24-hour / Timed Validity check:** Agar `is_permanent_active == False` aur `access_expires_at <= now` -> `403 Forbidden`.

### 6.3 7 Roles & 20 Permissions (RBAC Matrix from `seed_service.py`)
- **`super_admin`** — All 20 permissions (bypass check inside `require_permission`)
- **`library_admin`** — 19 permissions (all except `roles.manage`)
- **`librarian`** — `books.read/write`, `members.read/write`, `circulation.manage`, `fines.manage`, `acquisition.request/manage`, `serials.manage`, `digital.read/manage`, `inventory.manage`, `reports.view`
- **`assistant_librarian`** — Same as librarian minus `acquisition.*`
- **`faculty`** — `books.read`, `circulation.self`, `fines.view_own`, `acquisition.request`, `digital.read`
- **`student`** — `books.read`, `circulation.self`, `fines.view_own`, `digital.read`
- **`guest`** — `books.read`, `digital.read`

### 6.4 Auth Flows (`routers/auth.py`)
- **Self-Registration (`/api/auth/register`):**
  - Creates `User` (`is_permanent_active=False`, `access_expires_at=None`), `UserProfile` (roll number, branch, year), and `Member` record.
  - Agar `send_otp=true` ya `OTP_REQUIRE_ON_SELF_REGISTER=true`: 6-digit OTP generate -> previous active OTPs invalidated -> email sent (5 min expiry, 60s resend cooldown, 5 max attempts). `APP_DEBUG=true` aur email off ho to `dev_otp` response mein milta hai.
- **Verify OTP (`/api/auth/verify-otp`):**
  - Verifies HMAC hash, activates user + member, sets 24h access timer if non-permanent, logs in immediately with JWT + cookies.
- **Local Login (`/api/auth/login`):**
  - First sign-in par non-permanent user ka **24-hour clock** (`access_expires_at = now + 24h`) start hota hai jab tak Admin permanent ya custom timeline set na kare.
- **Google OAuth 2.0 (`/api/auth/google/config`, `/login`, `/callback`, `/exchange`):**
  1. `/google/login` creates signed CSRF `state` token + `eg_oauth_state` HttpOnly cookie -> redirects to Google.
  2. `/google/callback` verifies state CSRF, exchanges code for token, fetches `userinfo`, checks `verified_email`, links existing user by `google_sub` or `email` (sets `auth_provider="hybrid"` if previously local), or auto-creates `student` account (24h trial).
  3. Issues 2-minute `oauth_exchange` token + redirects to `/login.html?oauth_code=...` (and sets cookies).
  4. Frontend calls `POST /api/auth/google/exchange` to receive `TokenResponse` and store session.
- **Forgot / Reset Password (`/forgot-password`, `/reset-password`):**
  - Supports both 6-digit OTP reset AND random reset token reset (`PASSWORD_RESET_EXPIRE_MINUTES=30`).

---

## 7. Complete Database Schema (42 Tables)

Sabhi tables `PKType` use karti hain (`BIGINT UNSIGNED` on MySQL, `INTEGER` on SQLite) taaki MySQL/TiDB aur SQLite tests dono smoothly chalein.

### `models/core.py` — 9 Tables (RBAC, Org, Users, Audit, Settings)
1. `roles` — 7 system roles (`code`, `name`, `is_system`)
2. `permissions` — 20 granular permissions (`code`, `name`, `module`)
3. `role_permissions` — M:N mapping (`uq_role_permission`)
4. `libraries` — Institutional library metadata
5. `branches` — Wings/branches linked to library
6. `departments` — Academic departments (CSE, ECE, LIS, MGMT, ADMIN, AIML)
7. `users` — Credentials, role, active/approved/verified flags, `google_sub`, `auth_provider`, `is_permanent_active`, `access_expires_at`, password reset fields
8. `audit_logs` — Every action with `user_id`, `username`, `role_code`, `action`, `module`, `entity_type/id`, `details_json`, `ip_address`, `user_agent`, `status`
9. `library_settings` — Dynamic key-value config (`library_name`, `currency_symbol`, `default_fine_per_day`, `lost_book_multiplier`, `reservation_hold_hours`, `require_user_approval`)

### `models/catalog.py` — 8 Tables (Catalogue & Physical Copies)
10. `authors` — Author authority (`name`, `sort_name`, `orcid`, `nationality`)
11. `publishers` — Publisher directory
12. `categories` — Hierarchical categories (`parent_id`)
13. `subjects` — Subject headings (`authority_source="LCSH"`)
14. `classifications` — `DDC` / `UDC` / `LC` scheme+code (`uq_class_scheme_code`)
15. `books` — Bibliographic record (ISBN13/10, ISSN, `marc21_json`, `dublin_core_json`, `material_type`, `is_popular`, `is_reference_only`, `total_copies`, `available_copies`, `cover_image_url`)
16. `book_authors` — M:N with `role` (`author`/`co_author`/`editor`/`translator`) & `author_order`
17. `book_copies` — Individual physical copies (`accession_number`, `barcode`, `rfid_tag`, `rack_number`, `shelf_number`, `condition_status`, `availability_status`, `invoice_id`)

### `models/membership.py` — 2 Tables
18. `membership_categories` — Loan rules (`max_books`, `loan_days`, `max_renewals`, `fine_per_day`, `max_fine_limit`, `reservation_limit`, `validity_months`)
19. `members` — Member directory linked 1:1 to `users` (`member_code`, `barcode`, `qr_code_path`, `enrollment_number`, `course`, `designation`, `issue_date`, `expiry_date`, `status`, `max_books_override`)

### `models/circulation.py` — 6 Tables
20. `book_issues` — Active & historical loans (`issue_number`, `due_date`, `return_date`, `renewal_count`, `status`)
21. `book_returns` — Return transactions (`days_overdue`, `fine_amount`, `condition_on_return`, `damage_charge`)
22. `renewals` — Renewal audit history (`previous_due_date`, `new_due_date`)
23. `reservations` — FIFO queue (`queue_position`, `status`: waiting/ready/fulfilled/cancelled/expired, `expires_at`)
24. `fines` — Fines (`overdue`/`damage`/`lost`/`membership`/`other`, `amount`, `paid_amount`, `waived_amount`, `balance_amount`, `status`)
25. `fine_payments` — Payments (`receipt_number`, `payment_method`: cash/card/upi/online/bank_transfer, `transaction_ref`)

### `models/operations.py` — 13 Tables
26. `suppliers` — Vendors with GST, rating, bank details
27. `purchase_requests` — Faculty/staff book recommendations (`requested -> approved/rejected -> ordered -> received -> accessioned`)
28. `purchase_orders` — PO header with budget head & totals
29. `purchase_order_items` — Line items mapped to `books.id` upon accessioning
30. `invoices` — Vendor invoices with subtotal/tax/discount & `payment_status`
31. `journals` — Serials (`journal`/`magazine`/`newspaper`, ISSN, frequency, subscription dates)
32. `journal_issues` — Received/expected/missing/bound issues with barcodes
33. `digital_resources` — E-books/PDFs/theses/external links, `license_type`, `allow_download`, `access_roles`, `view_count`, `download_count`
34. `notifications` — In-app & email dispatch records (`email_sent`, `email_error`, `is_read`)
35. `barcode_records` — Registry of generated barcodes/QR/RFID tags
36. `inventory_verifications` — Stock audit sessions (`total_expected/verified/missing/damaged`)
37. `inventory_verification_items` — Per-copy audit scan results (`uq_ivi_ver_copy`)
38. `book_donations` — Student/faculty donated books review queue (`pending`/`approved`/`rejected`, `created_book_id`)

### `models/personal.py` — 4 Tables (Per-User Isolated)
39. `user_profiles` — `roll_number`, `branch_name`, `academic_year`, `bio`, `preferred_language`, `interests`, `reading_goal_books`, `email_notifications`, `show_reading_activity`
40. `otp_verifications` — Hashed 6-digit OTPs (`register`/`reset_password`/`login`), attempts, expiry, cooldown
41. `reading_history` — Progress tracker (0–100%, `reading`/`completed`/`borrowed`, notes)
42. `saved_books` — Private bookmarks (`uq_saved_user_book`, `uq_saved_user_digital`)

### Alembic Migrations (`backend/alembic/versions/`)
1. `20261218_0002_auth_otp_oauth_personal_library.py` — OAuth fields + personal library & OTP tables
2. `20261218_0003_user_24h_access_and_activation.py` — `is_permanent_active`, `access_expires_at`
3. `20261218_0004_user_academic_fields.py` — `roll_number`, `branch_name`, `academic_year`

---

## 8. Complete API Router Reference (All 14 Routers)

| Router Prefix | Key Endpoints |
|---|---|
| `/api/auth` (`auth.py`) | `POST /login`, `POST /register`, `POST /verify-otp`, `POST /resend-otp`, `POST /refresh`, `POST /logout`, `POST /forgot-password`, `POST /reset-password`, `GET /google/config`, `GET /google/login`, `GET /google/callback`, `POST /google/exchange`, `GET /me`, `PUT /profile` |
| `/api/admin` (`admin.py`) | `GET/POST /users`, `PUT /users/{id}/approve`, `PUT /users/{id}/toggle-active`, `POST /users/{id}/activate` (24h / custom / permanent), `PUT /users/{id}/role`, `GET /roles`, `GET /permissions`, `PUT /roles/{id}/permissions`, `GET /organization`, `POST /branches`, `POST /departments`, `GET /audit-logs`, `GET /settings`, `PUT /settings/{key}`, `POST /system/clean-reset`, `POST /system/seed-fresh` |
| OPAC & Books (`books.py`) | Public: `GET /api/opac/highlights`, `GET /api/opac/search`, `GET /api/opac/books/{id}` \| Staff: `GET /api/books/duplicates/check`, `GET/POST /api/books`, `PUT/DELETE /api/books/{id}`, `PUT /api/books/{id}/reference-only`, `POST /api/books/{id}/cover`, `POST /api/books/{id}/copies`, `PUT /api/copies/{id}`, `GET /api/catalog/metadata`, `POST /api/catalog/categories`, `POST /api/catalog/subjects`, `GET /api/books/import/template`, `POST /api/books/import`, `GET /api/books/scan/{code}` |
| `/api/members` (`members.py`) | `GET /categories`, `GET /import/template`, `GET/POST ""`, `GET/PUT /{id}`, `POST /{id}/renew`, `POST /{id}/status`, `GET /{id}/card`, `GET /{id}/card/pdf`, `GET /{id}/history`, `POST /import` |
| `/api/circulation` (`circulation.py`) | `GET /member-lookup/{id}`, `GET /copy-lookup/{id}`, `GET /overdue`, `GET /my-fine-timeline`, `GET /issues`, `POST /issue`, `POST /return`, `POST /renew`, `GET /issues/{id}/receipt/pdf`, `GET/POST /reservations`, `POST /reservations/{id}/cancel` |
| `/api/fines` (`fines.py`) | `GET ""`, `POST /{id}/pay`, `POST /{id}/waive`, `GET /payments/{id}/receipt/pdf` |
| `/api/donations` (`donations.py`) | `GET ""`, `POST ""`, `POST /{id}/decision` (Approve adds book/copies to catalogue) |
| `/api/acquisitions` (`acquisitions.py`) | `GET/POST /suppliers`, `GET/POST /requests`, `POST /requests/{id}/decision`, `GET/POST /orders`, `POST /orders/{id}/receive`, `POST /orders/{id}/accession`, `GET/POST /invoices`, `POST /invoices/{id}/pay` |
| `/api/serials` (`serials.py`) | `GET/POST ""`, `POST /{id}/issues`, `PUT /issues/{id}/status` |
| `/api/digital` (`digital.py`) | `GET ""`, `POST ""`, `GET /{id}/download` |
| `/api/inventory` (`inventory.py`) | `GET /barcode/scan/{code}`, `POST /barcode/generate/copy/{id}`, `GET /barcodes`, `GET/POST /verifications`, `GET /verifications/{id}`, `POST /verifications/{id}/scan`, `POST /verifications/{id}/reconcile`, `GET /rack-summary` |
| `/api/notifications` (`notifications.py`) | `GET ""`, `POST /{id}/read`, `POST /read-all`, `POST /dispatch-reminders` |
| `/api/personal` (`personal_library.py`) | `GET/PUT /profile`, `GET /dashboard`, `GET /my-books`, `GET/POST /saved-books`, `DELETE /saved-books/{id}`, `GET/POST /reading-history`, `DELETE /reading-history/{id}` |
| `/api/reports` (`reports.py`) | `GET /dashboard` (KPIs + charts), `GET /{report_type}?export_format=json\|csv\|excel\|pdf` — **7 report types:** `inventory`, `circulation`, `overdue`, `fines`, `membership`, `acquisition`, `lost_damaged` |
| Root (`main.py`) | `GET/HEAD /api/health`, `GET /api/app/android-info`, `GET /api/app/android-download` |

*(Plus `GET /docs` automatic Swagger UI from FastAPI.)*

---

## 9. Backend Services (`backend/app/services/`)

1. **`notification_service.py`** — Smart Email Priority Chain (Render free tier ports 25/465/587 block karta hai, isliye HTTPS relays supported hain):
   1. **Brevo API** (`BREVO_API_KEY` set hone par `https://api.brevo.com/v3/smtp/email`)
   2. **Email Webhook** (`EMAIL_WEBHOOK_URL` — e.g. Google Apps Script Gmail Web App)
   3. **Classic SMTP** (`SMTP_ENABLED=true`, supports SSL port `465` and STARTTLS port `587`)
   - `create_notification()` DB mein record save karta hai (`email_sent` + `email_error` track karke).
2. **`barcode_service.py`**:
   - `generate_barcode_image(code_value)` -> Code128 PNG saved in `/uploads/barcodes/`.
   - `generate_qr_image(payload, stem)` -> Navy `#0A192F` QR PNG saved in `/uploads/qrcodes/`.
   - `register_barcode_record(...)` -> Upserts `BarcodeRecord`.
3. **`pdf_service.py`**:
   - Branded ReportLab A4 styling (`NAVY #0A192F`, `ROYAL #1D4ED8`, `GOLD #C9A227`, `LIGHT_BG #F8FAFC`).
   - `build_table_pdf(...)` -> repeating headers, grid, alternating rows for all 7 institutional reports.
   - `build_receipt_pdf(...)` -> key-value receipt table for issues & fine payments.
4. **`audit_service.py`**:
   - `log_audit(...)` captures user, role, action, module, entity, `details_json`, IP address, user-agent (truncated to 250 chars), and status (`success`/`failure`).
5. **`seed_service.py`**:
   - `ensure_seed_data(db)` — idempotently checks if `Role` & `User` exist; if empty, triggers full seed.
   - `clean_reset_database(db, keep_superadmin=True)` — safely deletes operational & demo data in FK-safe order while keeping RBAC roles/permissions & optionally Super Admin.
   - `seed_fresh_real_library_data(db)` — batched SQL flushes (optimized for TiDB Cloud latency!) populating:
     - 7 roles, 20 permissions, role-permission matrix
     - 1 central library (`CENT-LIB`), 3 branches (`MAIN`, `ENG`, `REF`), 6 departments
     - 5 membership categories (`UG_STUDENT`, `PG_STUDENT`, `FACULTY`, `STAFF`, `GUEST`)
     - 10 users + profiles + 8 members
     - 23 real published textbooks (genuine Open Library ISBN-13s, covers `covers.openlibrary.org`, MARC21 & Dublin Core JSON) + copies
     - Sample active/overdue issues, fine, reservations, suppliers, PR/PO/Invoice
     - 4 real academic journals with genuine ISSNs (`Communications of the ACM`, `IEEE TSE`, `Nature`, `IEEE Spectrum`)
     - 5 open-access digital resources (Open Data Structures, Think Python, Deep Learning Book, OSTEP, MIT OCW 6.006)
     - 6 library settings + notification + stock audit

---

## 10. Frontend Architecture (`frontend/`)

### Core JS Modules
1. **`js/api.js`**:
   - Auto-detects `API_BASE`: uses `http://127.0.0.1:8000` on `file:` or non-8000 local ports, otherwise same-origin `""`.
   - `AuthStore`: manages `eg_access_token`, `eg_refresh_token`, `eg_user` in `localStorage` and maps role -> portal path.
   - `apiFetch()`: injects `Authorization: Bearer`, adds `X-CSRF-Token` from `eg_csrf_token` cookie on `POST/PUT/PATCH/DELETE`, sends `credentials: "include"`, **auto-refreshes expired access token on HTTP 401** once, and parses JSON/text errors cleanly.
   - `downloadWithAuth()`: streams authenticated PDF/Excel/CSV blobs to browser downloads.
2. **`js/ui.js`**:
   - Theme switcher (`light`/`dark` persisted in `localStorage` as `eg_theme` via `data-theme` attribute).
   - Toast stack (`success`/`error`/`info`, auto-dismiss 4.2s).
   - `UI.escape()` XSS sanitizer, `fmtDate`/`fmtDateTime` (`en-IN`), `fmtMoney` (`₹`).
   - `statusBadge()` semantic badges for 25+ workflow states.
   - Global modal, notification bell loader + mark read, profile & password modal.
   - `initAndroidDownloadButtons()` auto-fetches `/api/app/android-info` and updates APK link + version/size label.
   - Mobile responsive sidebar backdrop observer (`MutationObserver`).
3. **`js/opac.js`** — Public catalogue: highlights, multi-filter search, book card grid, book detail modal (MARC21/availability), save/reserve actions.
4. **`js/portal-member.js`** — Student & Faculty Portal:
   - Dashboard, My Fine Timeline, Catalogue search, Save to Personal Library, Log Reading Progress, My Profile, Saved Books, Reading History, Account Settings, Issued Books + Self-Renew, Reservations + Cancel, Fines, Digital Library, Digital ID Card (QR/Barcode), Donate Book, Faculty Recommendations.
5. **`js/portal-staff.js`** — Admin & Librarian Portal:
   - Dashboard with **Chart.js** visualizations + Reminder Dispatcher
   - Dedicated **Issue Book Desk** (member & copy live previews) & **Submit Book Desk**
   - Circulation Desk (overdue list, quick-fill return, renew, cancel reservation)
   - **WhatsApp Alerts:** `sendWhatsAppOverdueAlert()` & `sendWhatsAppFineAlert()` opening pre-filled `wa.me` links
   - Books Module (add/edit/delete, duplicate ISBN check, copies manager, barcode label generator, cover upload, reference-only toggle, bulk CSV/Excel import, **camera barcode scanner**)
   - Donations review (approve/reject -> auto-catalogue)
   - Members Module (add/renew/suspend, bulk import, printable ID card)
   - Fines (pay/waive + PDF receipts)
   - Acquisitions (suppliers, PR decisions, PO create/receive/accession, invoices pay)
   - Serials (journals & issue statuses)
   - Digital Library (upload licensed files)
   - Inventory Audits (start audit, scan items, reconcile)
   - Reports (preview + JSON/CSV/Excel/PDF download)
   - **Admin Only:** Users CRUD, Approve, Toggle Active, **Activate 24h / Custom Timeline / Permanent Modal**, Audit Logs, Settings, **Seed Fresh** & **Clean Reset** buttons.

---

## 11. Android App (`android-app/`)

- **App Name:** `e-Granthakya` | **Package:** `com.egranthakya.app` | **Version:** `1.0.0` (`versionCode = 1`)
- **Live Target URL:** `https://granthika.onrender.com`
- **Security:** `android:usesCleartextTraffic="false"` (HTTPS-only), signing secrets excluded from Git (`keystore.properties`, `*.jks`, `*.keystore` gitignored). Supports `keystore.properties` or env vars (`ANDROID_KEYSTORE_PATH`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`).
- **How `MainActivity.kt` Works:**
  1. Edge-to-edge Navy `#06101F` Jetpack Compose `Surface` with `systemBarsPadding()`.
  2. Custom splash screen (`granthika_splash_logo.png`) — minimum display `1000 ms`, safety timeout `9000 ms` so Render cold-start never freezes splash forever.
  3. Real-time internet check using `ConnectivityManager.NetworkCallback` with offline retry UI overlay.
  4. Full-featured `WebView` with JS, DOM storage, cookie sync (passes WebView cookies to `DownloadManager`!).
  5. `DownloadManager` handles PDF/receipt/export downloads straight into Android `Downloads` folder with notification.
  6. `ActivityResultContracts.StartActivityForResult` supports `<input type="file">` uploads inside WebView.
  7. Native Back button navigates WebView history before closing app.
  8. External app intents (`mailto:`, `tel:`, `wa.me`, external e-book URLs) open natively.

---

## 12. Demo Accounts (Seeded by `seed_service.py`)

| Role | Username | Email | Password | Portal |
|---|---|---|---|---|
| Super Admin | `superadmin` | `superadmin@granthalaya.edu` | `Admin@123` | `/admin/index.html` |
| Library Admin | `libadmin` | `libadmin@granthalaya.edu` | `LibAdmin@123` | `/admin/index.html` |
| Librarian | `librarian` | `librarian@granthalaya.edu` | `Librarian@123` | `/librarian/index.html` |
| Assistant Librarian | `assistant` | `assistant@granthalaya.edu` | `Assist@123` | `/librarian/index.html` |
| Faculty | `faculty1` | `sharma.faculty@granthalaya.edu` | `Faculty@123` | `/faculty/index.html` |
| Faculty 2 | `faculty2` | `iyer.ece@granthalaya.edu` | `Faculty@123` | `/faculty/index.html` |
| Student | `student1` | `aarav.student@granthalaya.edu` | `Student@123` | `/student/index.html` |
| Student 2 | `student2` | `diya.aiml@granthalaya.edu` | `Student@123` | `/student/index.html` |
| Student 3 | `student3` | `rohan.ece@granthalaya.edu` | `Student@123` | `/student/index.html` |
| Guest | `guest1` | `guest@granthalaya.edu` | `Guest@123` | `/opac.html` |

---

## 13. Deployment Configurations & Environment Variables

### Deployment Options
1. **Render.com (`render.yaml`):**
   - `runtime: python`, `plan: free`
   - `buildCommand: pip install -r backend/requirements.txt`
   - `startCommand: cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - `healthCheckPath: /api/health`
   - `JWT_SECRET_KEY` auto-generated; `DATABASE_URL` set manually (`sync: false`).
2. **Docker (`Dockerfile`):**
   - `python:3.12-slim`, copies `backend/`, `frontend/`, `database/`, creates `uploads/*` dirs, runs `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
3. **Vercel (`vercel.json` + `api/index.py`):**
   - Serverless rewrite routing everything to `api/index.py` which imports FastAPI `app`. Uploads move to `/tmp/granthika_uploads`.
4. **Windows Local Launcher (`start_app.ps1`):**
   - Auto-generates `backend/.env` if missing (with random 48-char JWT secret), imports `database/schema.sql` & `seed.sql` into MySQL, opens `login.html`, launches `uvicorn`.

### Key Environment Variables (`backend/.env.example`)
| Group | Variables |
|---|---|
| App | `APP_NAME`, `APP_ENV`, `APP_DEBUG`, `APP_HOST`, `APP_PORT`, `CORS_ORIGINS` |
| Database | `DATABASE_URL` (override) OR `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` |
| Auth & Cookies | `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `PASSWORD_RESET_EXPIRE_MINUTES`, `COOKIE_SECURE`, `COOKIE_SAMESITE` |
| Uploads & Limits | `UPLOAD_DIR`, `MAX_UPLOAD_SIZE_MB`, `RATE_LIMIT_REQUESTS`, `RATE_LIMIT_WINDOW_SECONDS` |
| Email Relays | `BREVO_API_KEY`, `EMAIL_WEBHOOK_URL`, `EMAIL_WEBHOOK_SECRET`, `SMTP_ENABLED`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USE_TLS`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME` |
| OTP | `OTP_EXPIRE_MINUTES`, `OTP_RESEND_COOLDOWN_SECONDS`, `OTP_MAX_ATTEMPTS`, `OTP_REQUIRE_ON_SELF_REGISTER` |
| Google OAuth | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` |
| Android APK | `ANDROID_APK_VERSION`, `ANDROID_APK_SIZE_MB`, `ANDROID_APK_DOWNLOAD_URL` |

---

## 14. End-to-End Automated Test Suite (`tests/`)

### `tests/test_api_e2e.py` (7 tests)
1. `test_01_authentication_and_roles`
2. `test_02_opac_public_search_and_book_crud`
3. `test_03_membership_crud_cards_and_bulk_import`
4. `test_04_circulation_fines_renewals_and_reservations`
5. `test_05_acquisitions_serials_digital_inventory_and_reports`
6. `test_06_frontend_pages_waivers_lost_and_audit`
7. `test_07_non_issuable_reading_only_and_student_book_donations`

### `tests/test_auth_personal_library.py` (9 tests)
1. `test_registration_validation_duplicate_and_otp_lifecycle`
2. `test_otp_expiry_and_attempt_limits`
3. `test_cookie_auth_csrf_protection_and_logout`
4. `test_forgot_and_reset_password_via_otp`
5. `test_google_oauth_new_and_existing_user_linking`
6. `test_personal_library_user_data_isolation`
7. `test_24h_trial_expiry_and_admin_timeline_activation`
8. `test_clean_reset_database_preserves_superadmin`
9. `test_android_apk_download_endpoints_and_ui_buttons`

### `tests/test_mysql_connection.py`
- Standalone script verifying live MySQL connectivity and tables.

---

## 15. Known Architecture Bottleneck (Render Health-Check Note)
- `backend/app/main.py` ke `lifespan()` mein DB check + `_sync_mysql_auth_and_personal_tables()` + `Base.metadata.create_all()` + `ensure_seed_data()` **synchronously** port `10000` bind hone se pehle chalte hain.
- `backend/app/database.py` mein PyMySQL ke liye explicit `connect_timeout` / `read_timeout` / `write_timeout` set nahi hain.
- Agar TiDB Cloud serverless cluster slow/paused ho ya schema DDL wait kare, to Render deploy `Waiting for internal health check ... /api/health` par atak sakta hai.
- **Recommended Fix:** Startup DDL/seed ko background task mein move karna, PyMySQL timeouts add karna, aur `/api/health` ko lightweight rakhna.
