import os
from functools import lru_cache
from pathlib import Path
from typing import List
from urllib.parse import quote_plus
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "GRANTHIKA"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    APP_HOST: str = "127.0.0.1"
    APP_PORT: int = 8000

    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "granthalaya_user"
    DB_PASSWORD: str = ""
    DB_NAME: str = "smart_e_granthalaya"
    DATABASE_URL: str = ""

    JWT_SECRET_KEY: str = "dev-only-change-in-production-e-granthalaya-secret-key-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 365
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30

    CORS_ORIGINS: str = "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5500,http://localhost:5500"

    UPLOAD_DIR: str = str(PROJECT_ROOT / "uploads")
    MAX_UPLOAD_SIZE_MB: int = 25

    RATE_LIMIT_REQUESTS: int = 120
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    SMTP_ENABLED: bool = False
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USE_TLS: bool = True
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "library@institution.edu"
    SMTP_FROM_NAME: str = "GRANTHIKA Library System"

    # Free HTTPS Email Relays (bypass Render free-tier outbound SMTP port blocks)
    BREVO_API_KEY: str = ""
    EMAIL_WEBHOOK_URL: str = ""
    EMAIL_WEBHOOK_SECRET: str = ""

    # Email OTP Settings (free SMTP + hashed storage)
    OTP_EXPIRE_MINUTES: int = 5
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_MAX_ATTEMPTS: int = 5
    OTP_REQUIRE_ON_SELF_REGISTER: bool = False

    # Google OAuth 2.0 (free Google Cloud Console OAuth credentials)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""

    # Cookie & Session Security
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    # Android App Distribution (Free GitHub apk-releases CDN URL or local fallback)
    ANDROID_APK_VERSION: str = "1.0.0"
    ANDROID_APK_SIZE_MB: str = "8.0 MB"
    ANDROID_APK_DOWNLOAD_URL: str = "https://github.com/guptaayush2005/granthika/raw/apk-releases/e-Granthakya-v1.0.0.apk"

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.DATABASE_URL:
            url = self.DATABASE_URL.strip()
            if url.startswith("mysql://"):
                url = "mysql+pymysql://" + url[len("mysql://"):]
            if "charset=" not in url and url.startswith("mysql+pymysql://"):
                sep = "&" if "?" in url else "?"
                url = f"{url}{sep}charset=utf8mb4"
            return url
        pwd = quote_plus(self.DB_PASSWORD) if self.DB_PASSWORD else ""
        auth = f"{self.DB_USER}:{pwd}" if pwd else self.DB_USER
        return f"mysql+pymysql://{auth}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def upload_path(self) -> Path:
        if os.environ.get("VERCEL"):
            p = Path("/tmp/granthika_uploads")
            p.mkdir(parents=True, exist_ok=True)
            return p
        p = Path(self.UPLOAD_DIR)
        if not p.is_absolute():
            p = (BASE_DIR / p).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
