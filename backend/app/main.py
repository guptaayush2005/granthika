from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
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
    reports,
    serials,
    auth,
)
from app.services.seed_service import ensure_seed_data

settings = get_settings()
FRONTEND_DIR = PROJECT_ROOT / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_info = check_db_connection()
    if db_info.get("connected"):
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            ensure_seed_data(db)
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
