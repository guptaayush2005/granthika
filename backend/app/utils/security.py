import hashlib
import hmac
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Set

import bcrypt
import jwt
from fastapi import HTTPException, UploadFile, status

from app.config import get_settings

settings = get_settings()

ALLOWED_IMAGE_EXTENSIONS: Set[str] = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
ALLOWED_DOC_EXTENSIONS: Set[str] = {".pdf", ".epub", ".txt", ".docx"}
ALLOWED_IMPORT_EXTENSIONS: Set[str] = {".csv", ".xlsx", ".xls"}


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(data: Dict[str, Any], expires_minutes: Optional[int] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    to_encode.setdefault("jti", secrets.token_hex(12))
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(data: Dict[str, Any], expires_days: Optional[int] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=expires_days or settings.REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.setdefault("jti", secrets.token_hex(12))
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def generate_session_id() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hmac.new(
        settings.JWT_SECRET_KEY.encode("utf-8"),
        (token or "").encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_token_hash(token: str, expected_hash: str) -> bool:
    if not token or not expected_hash:
        return False
    return hmac.compare_digest(hash_token(token), expected_hash)


def decode_token(token: str) -> Dict[str, Any]:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")


def generate_reset_token() -> str:
    return secrets.token_urlsafe(32)


def generate_numeric_otp(length: int = 6) -> str:
    upper = 10 ** length
    return f"{secrets.randbelow(upper):0{length}d}"


def hash_otp(email: str, purpose: str, otp: str) -> str:
    msg = f"{email.strip().lower()}:{purpose}:{otp.strip()}".encode("utf-8")
    return hmac.new(settings.JWT_SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_otp_hash(email: str, purpose: str, otp: str, expected_hash: str) -> bool:
    candidate = hash_otp(email, purpose, otp)
    return hmac.compare_digest(candidate, expected_hash or "")


def create_signed_ephemeral_token(data: Dict[str, Any], token_type: str, expires_minutes: int = 5) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
    to_encode.update({"exp": expire, "type": token_type})
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def generate_code(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%y%m%d")
    rand = secrets.token_hex(3).upper()
    return f"{prefix}-{stamp}-{rand}"


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "file")
    return re.sub(r"[^a-zA-Z0-9._-]", "_", base)


async def save_validated_upload(
    file: UploadFile,
    subdir: str,
    allowed_extensions: Set[str],
    max_mb: Optional[int] = None,
) -> tuple[str, int, str]:
    """Validate extension, MIME sanity, and size limit, then persist upload safely."""
    if not file or not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    clean_name = sanitize_filename(file.filename)
    ext = Path(clean_name).suffix.lower()
    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(allowed_extensions))}",
        )

    limit_bytes = (max_mb or settings.MAX_UPLOAD_SIZE_MB) * 1024 * 1024
    content = await file.read()
    size = len(content)
    if size == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if size > limit_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {max_mb or settings.MAX_UPLOAD_SIZE_MB} MB",
        )

    target_dir = settings.upload_path / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex[:12]}_{clean_name}"
    dest = target_dir / unique_name
    dest.write_bytes(content)

    rel_path = f"/uploads/{subdir}/{unique_name}"
    return rel_path, size, file.content_type or "application/octet-stream"
