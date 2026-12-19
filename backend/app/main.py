import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.config import PROJECT_ROOT, get_settings
from app.database import Base, SessionLocal, check_db_connection, engine
from app.middleware.rate_limiter import RateLimitMiddleware
from app.routers import (
    acquisitions,
    admin,
    books,
    circulation,
    digital,
    donations,
    fines,
    inventory,
    members,
    notifications,
    personal_library,
    reports,
    serials,
    auth,
)
from app.services.seed_service import ensure_seed_data

settings = get_settings()
FRONTEND_DIR = PROJECT_ROOT / "frontend"


def _sync_mysql_auth_and_personal_tables() -> None:
    """Ensure newly added tables & columns match existing users.id signedness on MySQL & TiDB Cloud."""
    if engine.dialect.name != "mysql":
        return
    with engine.begin() as conn:
        users_col = conn.execute(
            text("SELECT COLUMN_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'id'")
        ).scalar()
        if not users_col:
            return
        fk_type = "BIGINT UNSIGNED" if "unsigned" in str(users_col).lower() else "BIGINT"

        # Add new OAuth metadata columns on existing users table non-destructively (TiDB Cloud safe)
        for col_name, alter_sql in [
            ("google_sub", "ALTER TABLE users ADD COLUMN google_sub VARCHAR(255) NULL"),
            ("auth_provider", "ALTER TABLE users ADD COLUMN auth_provider VARCHAR(30) NOT NULL DEFAULT 'local'"),
            ("is_permanent_active", "ALTER TABLE users ADD COLUMN is_permanent_active BOOLEAN NOT NULL DEFAULT TRUE"),
            ("access_expires_at", "ALTER TABLE users ADD COLUMN access_expires_at DATETIME NULL"),
        ]:
            has_col = conn.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = :c"
                ),
                {"c": col_name},
            ).scalar()
            if not has_col:
                conn.execute(text(alter_sql))

        has_idx = conn.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'google_sub' AND NON_UNIQUE = 0"
            )
        ).scalar()
        if not has_idx:
            conn.execute(text("CREATE UNIQUE INDEX uq_users_google_sub ON users (google_sub)"))

        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS book_donations (
                id {fk_type} NOT NULL AUTO_INCREMENT PRIMARY KEY,
                donation_number VARCHAR(50) NOT NULL UNIQUE,
                donor_user_id {fk_type} NOT NULL,
                member_id {fk_type} NULL,
                title VARCHAR(300) NOT NULL,
                author_names VARCHAR(255),
                isbn VARCHAR(30),
                publisher_name VARCHAR(200),
                publication_year INT NULL,
                book_condition ENUM('new','good','fair') NOT NULL DEFAULT 'good',
                quantity INT NOT NULL DEFAULT 1,
                notes TEXT,
                status ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
                reviewed_by {fk_type} NULL,
                reviewed_at DATETIME NULL,
                review_notes VARCHAR(255),
                created_book_id {fk_type} NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                CONSTRAINT fk_don_user FOREIGN KEY (donor_user_id) REFERENCES users(id) ON DELETE CASCADE,
                CONSTRAINT fk_don_member FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE SET NULL,
                CONSTRAINT fk_don_reviewer FOREIGN KEY (reviewed_by) REFERENCES users(id) ON DELETE SET NULL,
                CONSTRAINT fk_don_book FOREIGN KEY (created_book_id) REFERENCES books(id) ON DELETE SET NULL
            ) ENGINE=InnoDB
        """))

        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS user_profiles (
                id {fk_type} NOT NULL AUTO_INCREMENT PRIMARY KEY,
                user_id {fk_type} NOT NULL UNIQUE,
                roll_number VARCHAR(80),
                branch_name VARCHAR(120),
                academic_year VARCHAR(60),
                bio TEXT,
                preferred_language VARCHAR(40) NOT NULL DEFAULT 'English',
                interests VARCHAR(255),
                reading_goal_books INT NOT NULL DEFAULT 12,
                email_notifications BOOLEAN NOT NULL DEFAULT TRUE,
                show_reading_activity BOOLEAN NOT NULL DEFAULT FALSE,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_up_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            ) ENGINE=InnoDB
        """))

        for col_name, alter_sql in [
            ("roll_number", "ALTER TABLE user_profiles ADD COLUMN roll_number VARCHAR(80) NULL"),
            ("branch_name", "ALTER TABLE user_profiles ADD COLUMN branch_name VARCHAR(120) NULL"),
            ("academic_year", "ALTER TABLE user_profiles ADD COLUMN academic_year VARCHAR(60) NULL"),
        ]:
            has_col = conn.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'user_profiles' AND COLUMN_NAME = :c"
                ),
                {"c": col_name},
            ).scalar()
            if not has_col:
                conn.execute(text(alter_sql))

        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS otp_verifications (
                id {fk_type} NOT NULL AUTO_INCREMENT PRIMARY KEY,
                user_id {fk_type} NULL,
                email VARCHAR(150) NOT NULL,
                purpose ENUM('register','reset_password','login') NOT NULL DEFAULT 'register',
                otp_hash VARCHAR(255) NOT NULL,
                attempts INT NOT NULL DEFAULT 0,
                max_attempts INT NOT NULL DEFAULT 5,
                expires_at DATETIME NOT NULL,
                resend_available_at DATETIME NOT NULL,
                consumed_at DATETIME NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_otp_email_purpose (email, purpose),
                CONSTRAINT fk_otp_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            ) ENGINE=InnoDB
        """))

        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS reading_history (
                id {fk_type} NOT NULL AUTO_INCREMENT PRIMARY KEY,
                user_id {fk_type} NOT NULL,
                book_id {fk_type} NULL,
                digital_resource_id {fk_type} NULL,
                title VARCHAR(300) NOT NULL,
                author_names VARCHAR(255),
                progress_percent INT NOT NULL DEFAULT 0,
                status ENUM('reading','completed','borrowed') NOT NULL DEFAULT 'reading',
                notes TEXT,
                last_read_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_rh_user_last_read (user_id, last_read_at),
                CONSTRAINT fk_rh_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                CONSTRAINT fk_rh_book FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE SET NULL,
                CONSTRAINT fk_rh_digital FOREIGN KEY (digital_resource_id) REFERENCES digital_resources(id) ON DELETE SET NULL
            ) ENGINE=InnoDB
        """))

        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS saved_books (
                id {fk_type} NOT NULL AUTO_INCREMENT PRIMARY KEY,
                user_id {fk_type} NOT NULL,
                book_id {fk_type} NULL,
                digital_resource_id {fk_type} NULL,
                title VARCHAR(300) NOT NULL,
                author_names VARCHAR(255),
                notes TEXT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_saved_user_book (user_id, book_id),
                UNIQUE KEY uq_saved_user_digital (user_id, digital_resource_id),
                INDEX idx_sb_user (user_id),
                CONSTRAINT fk_sb_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                CONSTRAINT fk_sb_book FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
                CONSTRAINT fk_sb_digital FOREIGN KEY (digital_resource_id) REFERENCES digital_resources(id) ON DELETE CASCADE
            ) ENGINE=InnoDB
        """))

        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS user_sessions (
                id {fk_type} NOT NULL AUTO_INCREMENT PRIMARY KEY,
                session_id VARCHAR(64) NOT NULL UNIQUE,
                user_id {fk_type} NOT NULL,
                refresh_token_hash VARCHAR(128) NOT NULL,
                user_agent VARCHAR(255) NULL,
                ip_address VARCHAR(64) NULL,
                is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
                revoked_reason VARCHAR(60) NULL,
                revoked_by {fk_type} NULL,
                revoked_at DATETIME NULL,
                last_seen_at DATETIME NULL,
                expires_at DATETIME NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_us_user_revoked (user_id, is_revoked),
                CONSTRAINT fk_us_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                CONSTRAINT fk_us_revoked_by FOREIGN KEY (revoked_by) REFERENCES users(id) ON DELETE SET NULL
            ) ENGINE=InnoDB
        """))


def _sync_super_admin_from_env(db) -> None:
    """Optionally sync Super Admin username & password from secure server env vars (no secrets in code)."""
    sa_username = os.environ.get("SUPER_ADMIN_USERNAME", "").strip()
    sa_password = os.environ.get("SUPER_ADMIN_PASSWORD", "")
    if not sa_username or not sa_password:
        return
    from app.models.core import Role, User
    from app.utils.security import hash_password, verify_password

    sa_role = db.query(Role).filter(Role.code == "super_admin").first()
    if not sa_role:
        return
    sa_user = (
        db.query(User)
        .filter(User.role_id == sa_role.id)
        .order_by(User.id.asc())
        .first()
    )
    if not sa_user:
        return
    changed = False
    if sa_user.username != sa_username:
        clash = db.query(User).filter(User.username == sa_username, User.id != sa_user.id).first()
        if not clash:
            sa_user.username = sa_username
            changed = True
    if not verify_password(sa_password, sa_user.password_hash):
        sa_user.password_hash = hash_password(sa_password)
        changed = True
    if not (sa_user.is_active and sa_user.is_approved and sa_user.is_verified and sa_user.is_permanent_active):
        sa_user.is_active = True
        sa_user.is_approved = True
        sa_user.is_verified = True
        sa_user.is_permanent_active = True
        sa_user.access_expires_at = None
        changed = True
    if changed:
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_info = check_db_connection()
    if db_info.get("connected"):
        _sync_mysql_auth_and_personal_tables()
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            ensure_seed_data(db)
            _sync_super_admin_from_env(db)
        finally:
            db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="Enterprise Library Automation & Management System inspired by NIC e-Granthalaya",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = settings.cors_origin_list or ["*"]
if settings.APP_DEBUG and "*" not in cors_origins and "null" not in cors_origins:
    cors_origins.append("null")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware)

# Register API routers
for r in (
    auth.router,
    admin.router,
    books.router,
    members.router,
    circulation.router,
    fines.router,
    donations.router,
    acquisitions.router,
    serials.router,
    digital.router,
    inventory.router,
    notifications.router,
    personal_library.router,
    reports.router,
):
    app.include_router(r)


@app.exception_handler(OperationalError)
async def db_operational_error_handler(request: Request, exc: OperationalError):
    return JSONResponse(
        status_code=503,
        content={
            "detail": "MySQL database is not connected. Please configure backend/.env and import database/schema.sql & database/seed.sql."
        },
    )


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health_check():
    db_status = check_db_connection()
    return {
        "status": "ok" if db_status.get("connected") else "degraded",
        "app": settings.APP_NAME,
        "database": db_status,
    }


def _find_local_apk_path() -> Path | None:
    candidates = [
        PROJECT_ROOT / "android-app" / "app" / "build" / "outputs" / "apk" / "release" / "app-release.apk",
        FRONTEND_DIR / "assets" / "e-Granthakya.apk",
        Path(tempfile.gettempdir()) / f"e-Granthakya-v{settings.ANDROID_APK_VERSION}.apk",
    ]
    for p in candidates:
        if p.is_file() and p.stat().st_size > 100_000:
            return p
    return None


@app.get("/api/app/android-info")
def android_app_info():
    local_apk = _find_local_apk_path()
    size_label = settings.ANDROID_APK_SIZE_MB
    if local_apk is not None:
        size_mb = local_apk.stat().st_size / (1024 * 1024)
        size_label = f"{size_mb:.1f} MB"
    has_direct_local = local_apk is not None
    has_remote_url = bool(settings.ANDROID_APK_DOWNLOAD_URL.strip())
    return {
        "app_name": "e-Granthakya",
        "package_name": "com.egranthakya.app",
        "version": settings.ANDROID_APK_VERSION,
        "size_label": size_label,
        "available": has_direct_local or has_remote_url,
        "download_url": "/api/app/android-download",
        "external_url": settings.ANDROID_APK_DOWNLOAD_URL.strip() or None,
    }


@app.get("/api/app/android-download")
async def android_app_download():
    import httpx

    filename = f"e-Granthakya-v{settings.ANDROID_APK_VERSION}.apk"
    local_apk = _find_local_apk_path()
    if local_apk is not None:
        return FileResponse(
            path=str(local_apk),
            media_type="application/vnd.android.package-archive",
            filename=filename,
        )

    remote_url = settings.ANDROID_APK_DOWNLOAD_URL.strip()
    if remote_url:
        # Vercel serverless functions have a 4.5 MB response payload limit; redirect straight to GitHub CDN
        if os.environ.get("VERCEL"):
            return RedirectResponse(url=remote_url, status_code=302)
        tmp_apk = Path(tempfile.gettempdir()) / filename
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=60.0) as client_http:
                r = await client_http.get(remote_url)
                if r.status_code == 200 and len(r.content) > 100_000:
                    tmp_apk.write_bytes(r.content)
                    return FileResponse(
                        path=str(tmp_apk),
                        media_type="application/vnd.android.package-archive",
                        filename=filename,
                    )
        except Exception:
            pass
        return RedirectResponse(url=remote_url, status_code=302)

    return JSONResponse(status_code=404, content={"detail": "Android APK is not available yet."})


# Serve uploads safely
app.mount("/uploads", StaticFiles(directory=str(settings.upload_path)), name="uploads")

# Serve Frontend static pages & assets
if FRONTEND_DIR.exists():
    for sub in ("css", "js", "assets"):
        subdir = FRONTEND_DIR / sub
        if subdir.exists():
            app.mount(f"/{sub}", StaticFiles(directory=str(subdir)), name=sub)

    @app.get("/")
    def serve_home():
        return FileResponse(str(FRONTEND_DIR / "login.html"))

    @app.get("/{page_path:path}")
    def serve_frontend_pages(page_path: str):
        if page_path.startswith("api/") or page_path.startswith("uploads/"):
            return {"detail": "Not found"}
        target = (FRONTEND_DIR / page_path).resolve()
        if str(target).startswith(str(FRONTEND_DIR.resolve())) and target.is_file():
            return FileResponse(str(target))
        if target.is_dir() and (target / "index.html").is_file():
            return FileResponse(str(target / "index.html"))
        return FileResponse(str(FRONTEND_DIR / "login.html"))
