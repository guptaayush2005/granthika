import html
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    Branch,
    Library,
    LibrarySetting,
    Member,
    MembershipCategory,
    OtpVerification,
    Role,
    User,
    UserProfile,
    UserSession,
)
from app.schemas.auth import (
    ForgotPasswordRequest,
    GoogleExchangeRequest,
    LoginRequest,
    OtpResendRequest,
    OtpVerifyRequest,
    ProfileUpdateRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserSummary,
)
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification, send_smtp_email
from app.utils.deps import (
    SESSION_TERMINATED_MESSAGE,
    get_current_user,
    get_user_permissions,
    validate_active_session,
)
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    create_signed_ephemeral_token,
    decode_token,
    generate_code,
    generate_numeric_otp,
    generate_reset_token,
    generate_session_id,
    hash_otp,
    hash_password,
    hash_token,
    verify_otp_hash,
    verify_password,
    verify_token_hash,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & Account"])
settings = get_settings()

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _as_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _build_user_summary(user: User, db: Session) -> UserSummary:
    role = db.get(Role, user.role_id)
    perms = sorted(get_user_permissions(user))
    member = db.query(Member).filter(Member.user_id == user.id).first()
    return UserSummary(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        avatar_url=user.avatar_url,
        role_code=role.code if role else "guest",
        role_name=role.name if role else "Guest",
        is_active=user.is_active,
        is_approved=user.is_approved,
        is_verified=user.is_verified,
        auth_provider=getattr(user, "auth_provider", "local") or "local",
        is_permanent_active=getattr(user, "is_permanent_active", True),
        access_expires_at=getattr(user, "access_expires_at", None),
        member_id=member.id if member else None,
        member_code=member.member_code if member else None,
        permissions=perms,
        last_login_at=user.last_login_at,
    )


def _set_auth_cookies(
    response: Response,
    access_token: str,
    refresh_token: Optional[str] = None,
    csrf_token: Optional[str] = None,
) -> str:
    csrf = csrf_token or secrets.token_urlsafe(24)
    response.set_cookie(
        key="eg_access_token",
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    if refresh_token:
        response.set_cookie(
            key="eg_refresh_token",
            value=refresh_token,
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite=settings.COOKIE_SAMESITE,
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
            path="/",
        )
    response.set_cookie(
        key="eg_csrf_token",
        value=csrf,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/",
    )
    return csrf


def _clear_auth_cookies(response: Response) -> None:
    for cookie_name in ("eg_access_token", "eg_refresh_token", "eg_csrf_token", "eg_oauth_state"):
        response.delete_cookie(key=cookie_name, path="/")


def _issue_session_response(
    user: User,
    db: Session,
    response: Response,
    request: Optional[Request] = None,
    existing_session: Optional[UserSession] = None,
) -> TokenResponse:
    summary = _build_user_summary(user, db)
    now = _utc_now_naive()
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    ip_addr = request.client.host if (request and request.client) else None
    ua = request.headers.get("user-agent", "")[:250] if request else None

    if existing_session is not None:
        sess = existing_session
        sess.last_seen_at = now
        sess.expires_at = expires_at
        if ip_addr:
            sess.ip_address = ip_addr
        if ua:
            sess.user_agent = ua
    else:
        sess = UserSession(
            session_id=generate_session_id(),
            user_id=user.id,
            refresh_token_hash="pending",
            user_agent=ua,
            ip_address=ip_addr,
            is_revoked=False,
            last_seen_at=now,
            expires_at=expires_at,
        )
        db.add(sess)
        db.flush()

    token_payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": summary.role_code,
        "sid": sess.session_id,
    }
    access_token = create_access_token(token_payload)
    refresh_token = create_refresh_token(token_payload)
    sess.refresh_token_hash = hash_token(refresh_token)
    db.commit()

    csrf_token = _set_auth_cookies(response, access_token, refresh_token)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
        session_id=sess.session_id,
        user=summary,
    )


def _derive_unique_username(db: Session, email: str, preferred_username: Optional[str] = None) -> str:
    if preferred_username:
        candidate = preferred_username.strip()
        if not db.query(User).filter(User.username == candidate).first():
            return candidate
    base = re.sub(r"[^a-zA-Z0-9._-]", "", email.split("@")[0])[:40] or "reader"
    candidate = base
    idx = 1
    while db.query(User).filter(User.username == candidate).first():
        idx += 1
        candidate = f"{base}{idx}"
    return candidate


def _ensure_user_profile_and_member(
    db: Session,
    user: User,
    role_code: str,
    enrollment_number: Optional[str] = None,
    branch_name: Optional[str] = None,
    academic_year: Optional[str] = None,
    course: Optional[str] = None,
    department_id: Optional[int] = None,
) -> None:
    resolved_branch = (branch_name or course or "").strip() or None
    resolved_roll = (enrollment_number or "").strip() or None
    resolved_year = (academic_year or "").strip() or None

    prof = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if not prof:
        db.add(
            UserProfile(
                user_id=user.id,
                roll_number=resolved_roll,
                branch_name=resolved_branch,
                academic_year=resolved_year,
                preferred_language="English",
                reading_goal_books=12,
            )
        )
    else:
        if resolved_roll and not prof.roll_number:
            prof.roll_number = resolved_roll
        if resolved_branch and not prof.branch_name:
            prof.branch_name = resolved_branch
        if resolved_year and not prof.academic_year:
            prof.academic_year = resolved_year

    if not db.query(Member).filter(Member.user_id == user.id).first():
        cat_code = "FACULTY" if role_code == "faculty" else ("GUEST" if role_code == "guest" else "UG_STUDENT")
        mcat = db.query(MembershipCategory).filter(MembershipCategory.code == cat_code).first()
        if not mcat:
            mcat = db.query(MembershipCategory).first()
        lib = db.query(Library).first()
        branch = db.query(Branch).first()
        if mcat and lib:
            now = _utc_now_naive()
            member = Member(
                member_code=generate_code("MEM"),
                user_id=user.id,
                library_id=lib.id,
                branch_id=branch.id if branch else None,
                department_id=department_id,
                category_id=mcat.id,
                full_name=user.full_name,
                enrollment_number=resolved_roll,
                course=resolved_branch,
                designation=resolved_year,
                email=user.email,
                phone=user.phone,
                barcode=generate_code("MBR"),
                issue_date=now.date(),
                expiry_date=(now + timedelta(days=365)).date(),
                status="active" if user.is_approved else "pending",
            )
            db.add(member)


def _email_delivery_configured() -> bool:
    return bool(settings.BREVO_API_KEY or settings.EMAIL_WEBHOOK_URL or settings.SMTP_ENABLED)


def _create_and_send_otp(
    db: Session,
    email: str,
    purpose: str,
    user_id: Optional[int] = None,
    full_name: str = "Reader",
) -> tuple[OtpVerification, str, bool, Optional[str]]:
    now = _utc_now_naive()
    active = (
        db.query(OtpVerification)
        .filter(
            OtpVerification.email == email,
            OtpVerification.purpose == purpose,
            OtpVerification.consumed_at.is_(None),
            OtpVerification.expires_at > now,
        )
        .order_by(OtpVerification.id.desc())
        .first()
    )
    if active and _as_naive_utc(active.resend_available_at) > now:
        wait_sec = max(1, int((_as_naive_utc(active.resend_available_at) - now).total_seconds()))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {wait_sec}s before requesting another verification code.",
        )

    # Mark previous unconsumed OTPs for this email & purpose as consumed so only latest works
    db.query(OtpVerification).filter(
        OtpVerification.email == email,
        OtpVerification.purpose == purpose,
        OtpVerification.consumed_at.is_(None),
    ).update({"consumed_at": now})

    otp_code = generate_numeric_otp(6)
    otp_record = OtpVerification(
        user_id=user_id,
        email=email,
        purpose=purpose,
        otp_hash=hash_otp(email, purpose, otp_code),
        attempts=0,
        max_attempts=settings.OTP_MAX_ATTEMPTS,
        expires_at=now + timedelta(minutes=settings.OTP_EXPIRE_MINUTES),
        resend_available_at=now + timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS),
    )
    db.add(otp_record)
    db.flush()

    subject_label = "Verify Your GRANTHIKA Email" if purpose == "register" else "GRANTHIKA Password Reset OTP"
    safe_name = html.escape(full_name or "Reader")
    body_text = (
        f"Hello {full_name or 'Reader'},\n\n"
        f"Your 6-digit GRANTHIKA verification code is: {otp_code}\n"
        f"This code expires in {settings.OTP_EXPIRE_MINUTES} minutes.\n"
        f"If you did not request this, please ignore this email.\n"
    )
    body_html = (
        f"<div style='font-family:Arial,sans-serif;max-width:520px;padding:20px;border:1px solid #e2e8f0;border-radius:12px;'>"
        f"<h2 style='color:#0a1931;margin:0 0 8px;'>GRANTHIKA Library Security</h2>"
        f"<p>Hello <strong>{safe_name}</strong>,</p>"
        f"<p>Use the 6-digit verification code below (valid for {settings.OTP_EXPIRE_MINUTES} minutes):</p>"
        f"<div style='font-size:28px;font-weight:800;letter-spacing:6px;padding:14px 20px;background:#f8fafc;"
        f"border:1px dashed #c9a227;border-radius:8px;text-align:center;color:#0a1931;'>{otp_code}</div>"
        f"<p style='color:#64748b;font-size:12px;margin-top:16px;'>Never share this code with anyone.</p></div>"
    )
    email_sent, email_error = send_smtp_email(email, subject_label, body_text, body_html)
    return otp_record, otp_code, bool(email_sent), email_error


def _verify_otp_code(db: Session, email: str, purpose: str, otp: str) -> OtpVerification:
    now = _utc_now_naive()
    record = (
        db.query(OtpVerification)
        .filter(
            OtpVerification.email == email.strip().lower(),
            OtpVerification.purpose == purpose,
            OtpVerification.consumed_at.is_(None),
        )
        .order_by(OtpVerification.id.desc())
        .first()
    )
    if not record:
        raise HTTPException(status_code=400, detail="No active OTP verification request found. Please request a new OTP.")
    if _as_naive_utc(record.expires_at) < now:
        record.consumed_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="OTP has expired. Please request a new 6-digit code.")
    if record.attempts >= record.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP attempts exceeded. Please request a new verification code.",
        )

    if not verify_otp_hash(email, purpose, otp, record.otp_hash):
        record.attempts += 1
        remaining = max(0, record.max_attempts - record.attempts)
        db.commit()
        if remaining == 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum OTP attempts exceeded. Please request a new verification code.",
            )
        raise HTTPException(status_code=400, detail=f"Invalid OTP code. {remaining} attempt(s) remaining.")

    record.consumed_at = now
    db.flush()
    return record


def _resolve_google_redirect_uri(request: Request) -> str:
    if settings.GOOGLE_REDIRECT_URI:
        return settings.GOOGLE_REDIRECT_URI
    return str(request.url_for("google_oauth_callback"))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ident = payload.username_or_email.strip()
    user = (
        db.query(User)
        .filter(or_(User.username == ident, User.email == ident.lower(), User.email == ident))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(
            db,
            user=user,
            action="auth.login",
            module="authentication",
            status="failure",
            details={"username_or_email": ident},
            request=request,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username/email or password")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account has been suspended or deactivated")

    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification pending. Please enter your 6-digit OTP to activate your account.",
        )

    if not user.is_approved:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is awaiting administrator approval",
        )

    now = _utc_now_naive()
    if not getattr(user, "is_permanent_active", True):
        if user.access_expires_at is None:
            # 24-hour temporary validity starts on first sign-in until Admin activates permanently or with timeline
            user.access_expires_at = now + timedelta(hours=24)
        elif _as_naive_utc(user.access_expires_at) <= now:
            log_audit(
                db,
                user=user,
                action="auth.login_expired",
                module="authentication",
                status="failure",
                request=request,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your 24-hour / timed library access has expired. Please ask the Library Admin to activate your account.",
            )

    user.last_login_at = now
    _ensure_user_profile_and_member(db, user, db.get(Role, user.role_id).code if user.role_id else "student")
    log_audit(db, user=user, action="auth.login", module="authentication", status="success", request=request)
    db.commit()
    db.refresh(user)
    return _issue_session_response(user, db, response, request=request)


@router.post("/register")
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()
    if db.query(User).filter(User.email == normalized_email).first():
        raise HTTPException(status_code=400, detail="An account with this email address already exists")

    if payload.username and db.query(User).filter(User.username == payload.username.strip()).first():
        raise HTTPException(status_code=400, detail="Username is already taken")

    role = db.query(Role).filter(Role.code == payload.role_code).first()
    if not role:
        raise HTTPException(status_code=400, detail="Requested registration role is invalid")

    approval_setting = db.query(LibrarySetting).filter(LibrarySetting.setting_key == "require_user_approval").first()
    require_approval = (approval_setting.setting_value.lower() == "true") if approval_setting else False
    use_otp_flow = bool(payload.send_otp or settings.OTP_REQUIRE_ON_SELF_REGISTER)

    lib = db.query(Library).first()
    branch = db.query(Branch).first()
    username = _derive_unique_username(db, normalized_email, payload.username)

    user = User(
        username=username,
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        role_id=role.id,
        library_id=lib.id if lib else None,
        branch_id=branch.id if branch else None,
        department_id=payload.department_id,
        is_active=True,
        is_approved=(False if (require_approval and not use_otp_flow) else (False if use_otp_flow else True)),
        is_verified=not use_otp_flow,
        is_permanent_active=False,
        access_expires_at=None,
        auth_provider="local",
    )
    db.add(user)
    db.flush()

    _ensure_user_profile_and_member(
        db,
        user=user,
        role_code=role.code,
        enrollment_number=payload.enrollment_number,
        branch_name=payload.branch_name,
        academic_year=payload.academic_year,
        course=payload.course,
        department_id=payload.department_id,
    )

    if use_otp_flow:
        _, otp_code, email_sent, email_error = _create_and_send_otp(
            db,
            email=normalized_email,
            purpose="register",
            user_id=user.id,
            full_name=user.full_name,
        )
        log_audit(
            db,
            user=user,
            action="auth.register_otp",
            module="authentication",
            entity_type="user",
            entity_id=user.id,
            details={"email_sent": email_sent, "email_error": email_error},
            request=request,
        )
        db.commit()
        resp = {
            "message": (
                "Registration created! Enter the 6-digit OTP sent to your email within 5 minutes to activate your account."
                if email_sent
                else (
                    f"Account created, but email OTP could not be sent ({email_error}). Configure email delivery on server."
                    if not settings.APP_DEBUG
                    else "Account created! Email delivery is disabled locally — use the development OTP code below."
                )
            ),
            "user_id": user.id,
            "username": user.username,
            "email": user.email,
            "otp_required": True,
            "is_approved": user.is_approved,
            "expires_in_seconds": settings.OTP_EXPIRE_MINUTES * 60,
            "cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
            "email_sent": email_sent,
            "email_error": email_error if not email_sent else None,
        }
        if settings.APP_DEBUG and not email_sent:
            resp["dev_otp"] = otp_code
        return resp

    create_notification(
        db,
        user_id=user.id,
        title="Welcome to GRANTHIKA",
        message=(
            "Your registration has been submitted for administrator approval."
            if not user.is_approved
            else "Your library portal account is active. You may now browse and reserve books."
        ),
        notification_type="system",
    )
    log_audit(
        db,
        user=user,
        action="auth.register",
        module="authentication",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return {
        "message": (
            "Registration submitted. Your account will be active once approved by the library administrator."
            if not user.is_approved
            else "Registration complete! You may sign in immediately."
        ),
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "otp_required": False,
        "is_approved": user.is_approved,
    }


@router.post("/verify-otp")
def verify_otp(payload: OtpVerifyRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    record = _verify_otp_code(db, email=email, purpose=payload.purpose, otp=payload.otp)

    if payload.purpose == "register":
        user = db.query(User).filter(User.email == email).first()
        if not user:
            raise HTTPException(status_code=404, detail="User account not found")
        user.is_verified = True
        user.is_approved = True
        user.is_active = True
        now = _utc_now_naive()
        if not getattr(user, "is_permanent_active", True) and user.access_expires_at is None:
            user.access_expires_at = now + timedelta(hours=24)
        user.last_login_at = now
        member = db.query(Member).filter(Member.user_id == user.id).first()
        if member and member.status == "pending":
            member.status = "active"
        _ensure_user_profile_and_member(db, user, db.get(Role, user.role_id).code if user.role_id else "student")
        create_notification(
            db,
            user_id=user.id,
            title="Email Verified & Account Activated",
            message="Your email has been verified. Welcome to your personal GRANTHIKA digital library!",
            notification_type="system",
        )
        log_audit(
            db,
            user=user,
            action="auth.verify_otp",
            module="authentication",
            entity_type="otp",
            entity_id=record.id,
            request=request,
        )
        db.commit()
        db.refresh(user)
        session_data = _issue_session_response(user, db, response, request=request).model_dump()
        session_data["message"] = "Email verified successfully! Your account is now active."
        return session_data

    db.commit()
    return {"message": "OTP verified successfully", "verified": True}


@router.post("/resend-otp")
def resend_otp(payload: OtpResendRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="No account found with this email address")
    if payload.purpose == "register" and user.is_verified:
        raise HTTPException(status_code=400, detail="This account is already verified. Please sign in.")

    _, otp_code, email_sent, email_error = _create_and_send_otp(
        db,
        email=email,
        purpose=payload.purpose,
        user_id=user.id,
        full_name=user.full_name,
    )
    log_audit(db, user=user, action="auth.resend_otp", module="authentication", details={"purpose": payload.purpose, "email_sent": email_sent, "email_error": email_error}, request=request)
    db.commit()
    resp = {
        "message": (
            f"A fresh 6-digit OTP has been sent to {email}."
            if email_sent
            else f"Could not send email OTP ({email_error})."
        ),
        "expires_in_seconds": settings.OTP_EXPIRE_MINUTES * 60,
        "cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
        "email_sent": email_sent,
        "email_error": email_error if not email_sent else None,
    }
    if settings.APP_DEBUG and not email_sent:
        resp["dev_otp"] = otp_code
    return resp


@router.post("/refresh")
def refresh_token(
    request: Request,
    response: Response,
    refresh_token: Optional[str] = None,
    payload_body: Optional[RefreshTokenRequest] = Body(default=None),
    db: Session = Depends(get_db),
):
    tok = (
        (payload_body.refresh_token if payload_body and payload_body.refresh_token else None)
        or refresh_token
        or request.cookies.get("eg_refresh_token")
    )
    if not tok:
        raise HTTPException(status_code=401, detail="Refresh token not provided")
    payload = decode_token(tok)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token type")

    user_id = int(payload["sub"])
    sess = validate_active_session(db, payload.get("sid"), user_id)

    # Refresh token rotation check — detect replay of an already-rotated token
    if not verify_token_hash(tok, sess.refresh_token_hash):
        sess.is_revoked = True
        sess.revoked_reason = "token_reuse_detected"
        sess.revoked_at = _utc_now_naive()
        log_audit(
            db,
            action="auth.refresh_token_reuse",
            module="authentication",
            entity_type="session",
            entity_id=sess.session_id,
            status="failure",
            request=request,
        )
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=401,
            detail="Session invalidated due to token reuse. Please login again.",
            headers={"X-Session-Status": "revoked"},
        )

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account no longer active")
    if not user.is_verified:
        raise HTTPException(status_code=403, detail="Email verification pending")
    if not user.is_approved:
        raise HTTPException(status_code=403, detail="Account is pending admin approval")

    now = _utc_now_naive()
    if not getattr(user, "is_permanent_active", True) and user.access_expires_at:
        if _as_naive_utc(user.access_expires_at) <= now:
            raise HTTPException(
                status_code=403,
                detail="Your 24-hour / timed access has expired. Contact Library Admin to activate your account.",
            )

    role = db.get(Role, user.role_id)
    tok_payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": role.code if role else "guest",
        "sid": sess.session_id,
    }
    new_access = create_access_token(tok_payload)
    new_refresh = create_refresh_token(tok_payload)
    sess.refresh_token_hash = hash_token(new_refresh)
    sess.last_seen_at = now
    sess.expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    db.commit()

    csrf = _set_auth_cookies(response, new_access, new_refresh)
    return {
        "access_token": new_access,
        "refresh_token": new_refresh,
        "token_type": "bearer",
        "csrf_token": csrf,
        "session_id": sess.session_id,
    }


@router.get("/session-status")
def session_status(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sess: Optional[UserSession] = getattr(request.state, "session", None)
    if sess is not None:
        now = _utc_now_naive()
        last = _as_naive_utc(sess.last_seen_at) if sess.last_seen_at else None
        if last is None or (now - last).total_seconds() >= 60:
            sess.last_seen_at = now
            db.commit()
    return {
        "valid": True,
        "user_id": current_user.id,
        "session_id": getattr(request.state, "session_id", None),
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw_tokens = []
    auth_hdr = request.headers.get("authorization") or ""
    if auth_hdr.lower().startswith("bearer "):
        raw_tokens.append(auth_hdr[7:].strip())
    if request.cookies.get("eg_access_token"):
        raw_tokens.append(request.cookies.get("eg_access_token"))
    if request.cookies.get("eg_refresh_token"):
        raw_tokens.append(request.cookies.get("eg_refresh_token"))

    revoked_sid = None
    now = _utc_now_naive()
    for raw in raw_tokens:
        try:
            payload = decode_token(raw)
        except HTTPException:
            continue
        sid = payload.get("sid")
        if sid:
            sess = db.query(UserSession).filter(UserSession.session_id == sid).first()
            if sess and not sess.is_revoked:
                sess.is_revoked = True
                sess.revoked_reason = "user_logout"
                sess.revoked_at = now
                revoked_sid = sid
            break

    _clear_auth_cookies(response)
    log_audit(
        db,
        action="auth.logout",
        module="authentication",
        entity_type="session" if revoked_sid else None,
        entity_id=revoked_sid,
        status="success",
        request=request,
    )
    db.commit()
    return {"message": "Signed out cleanly"}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        return {
            "message": "If an account exists for that email address, reset instructions and a 6-digit OTP have been dispatched."
        }

    token = generate_reset_token()
    user.password_reset_token = token
    user.password_reset_expires_at = _utc_now_naive() + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)

    # Also generate a 6-digit hashed OTP for quick password reset
    try:
        _, otp_code, email_sent, email_error = _create_and_send_otp(
            db,
            email=email,
            purpose="reset_password",
            user_id=user.id,
            full_name=user.full_name,
        )
    except HTTPException:
        otp_code = None
        email_sent, email_error = send_smtp_email(
            user.email,
            "GRANTHIKA Password Reset Request",
            f"Hello {user.full_name},\n\nUse this reset token within {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes:\n{token}\n",
        )

    log_audit(db, user=user, action="auth.forgot_password", module="authentication", details={"email_sent": email_sent, "email_error": email_error}, request=request)
    db.commit()

    resp = {
        "message": (
            "A 6-digit OTP and password reset instructions have been sent to your registered email."
            if email_sent
            else f"Password reset email could not be sent ({email_error})."
        ),
        "otp_sent": email_sent,
        "email_error": email_error if not email_sent else None,
    }
    if settings.APP_DEBUG:
        resp["dev_reset_token"] = token
        if otp_code and not email_sent:
            resp["dev_otp"] = otp_code
    return resp


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    now = _utc_now_naive()
    user: Optional[User] = None

    if payload.email and payload.otp:
        email = payload.email.strip().lower()
        _verify_otp_code(db, email=email, purpose="reset_password", otp=payload.otp)
        user = db.query(User).filter(User.email == email).first()
        if not user:
            raise HTTPException(status_code=404, detail="Account not found")
    elif payload.token:
        user = db.query(User).filter(User.password_reset_token == payload.token).first()
        if not user or not user.password_reset_expires_at:
            raise HTTPException(status_code=400, detail="Invalid or expired password reset token")
        if _as_naive_utc(user.password_reset_expires_at) < now:
            raise HTTPException(status_code=400, detail="Password reset token has expired")
    else:
        raise HTTPException(status_code=400, detail="Reset token or Email + OTP is required")

    user.password_hash = hash_password(payload.new_password)
    user.password_reset_token = None
    user.password_reset_expires_at = None
    if not user.is_verified:
        user.is_verified = True
        user.is_approved = True
    log_audit(db, user=user, action="auth.reset_password", module="authentication", request=request)
    db.commit()
    return {"message": "Password updated successfully. You may now sign in."}


@router.get("/google/config")
def google_oauth_config():
    return {
        "enabled": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
    }


@router.get("/google/login")
def google_oauth_login(
    request: Request,
    client: Optional[str] = Query(None),
):
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth is not configured yet. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in environment variables.",
        )
    nonce = secrets.token_urlsafe(24)
    app_client = "android" if (client or "").strip().lower() == "android" else "web"
    state_token = create_signed_ephemeral_token(
        {"nonce": nonce, "app_client": app_client},
        token_type="oauth_state",
        expires_minutes=10,
    )
    redirect_uri = _resolve_google_redirect_uri(request)
    query = urlencode(
        {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state_token,
            "access_type": "online",
            "prompt": "select_account",
        }
    )
    resp = RedirectResponse(url=f"{GOOGLE_AUTH_URL}?{query}", status_code=302)
    resp.set_cookie(
        key="eg_oauth_state",
        value=state_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=600,
        path="/",
    )
    return resp


async def _fetch_google_userinfo(code: str, redirect_uri: str) -> dict:
    async with httpx.AsyncClient(timeout=15.0) as client_http:
        tok_res = await client_http.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if tok_res.status_code != 200:
            raise HTTPException(status_code=400, detail="Google token exchange failed")
        tok_json = tok_res.json()
        access_tok = tok_json.get("access_token")
        if not access_tok:
            raise HTTPException(status_code=400, detail="Missing access_token from Google OAuth")

        ui_res = await client_http.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_tok}"},
        )
        if ui_res.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to retrieve Google user profile")
        return ui_res.json()


@router.get("/google/callback", name="google_oauth_callback")
async def google_oauth_callback(
    request: Request,
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    if error:
        if state:
            try:
                sp = decode_token(state)
                if sp.get("type") == "oauth_state" and sp.get("app_client") == "android":
                    deep_err = f"egranthakya://auth?{urlencode({'oauth_error': error})}"
                    return RedirectResponse(url=deep_err, status_code=302)
            except HTTPException:
                pass
        return RedirectResponse(url=f"/login.html?{urlencode({'oauth_error': error})}", status_code=302)
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        return RedirectResponse(url="/login.html?oauth_error=google_not_configured", status_code=302)

    cookie_state = request.cookies.get("eg_oauth_state") or ""
    if not state or not cookie_state or not secrets.compare_digest(state, cookie_state):
        raise HTTPException(status_code=403, detail="Invalid OAuth CSRF state parameter")
    state_payload = decode_token(state)
    if state_payload.get("type") != "oauth_state":
        raise HTTPException(status_code=403, detail="Invalid OAuth state token")
    if not code:
        raise HTTPException(status_code=400, detail="Authorization code missing from Google callback")

    redirect_uri = _resolve_google_redirect_uri(request)
    profile = await _fetch_google_userinfo(code=code, redirect_uri=redirect_uri)

    google_sub = str(profile.get("id") or profile.get("sub") or "")
    email = str(profile.get("email") or "").strip().lower()
    email_verified = bool(profile.get("verified_email", profile.get("email_verified", False)))
    full_name = str(profile.get("name") or email.split("@")[0] or "Google User").strip()
    avatar_url = profile.get("picture")

    if not email or not email_verified:
        raise HTTPException(status_code=403, detail="Google account must have a verified email address")

    user = None
    if google_sub:
        user = db.query(User).filter(User.google_sub == google_sub).first()
    if not user:
        user = db.query(User).filter(User.email == email).first()

    if user:
        if not user.is_active:
            raise HTTPException(status_code=403, detail="Your account has been suspended or deactivated")
        if google_sub and not user.google_sub:
            user.google_sub = google_sub
        user.auth_provider = "hybrid" if user.auth_provider == "local" else "google"
        user.is_verified = True
        user.is_approved = True
        if avatar_url and not user.avatar_url:
            user.avatar_url = avatar_url
        user.last_login_at = _utc_now_naive()
    else:
        role = db.query(Role).filter(Role.code == "student").first()
        if not role:
            raise HTTPException(status_code=500, detail="Student role not configured")
        lib = db.query(Library).first()
        branch = db.query(Branch).first()
        user = User(
            username=_derive_unique_username(db, email),
            email=email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            full_name=full_name,
            avatar_url=avatar_url,
            google_sub=google_sub or None,
            auth_provider="google",
            role_id=role.id,
            library_id=lib.id if lib else None,
            branch_id=branch.id if branch else None,
            is_active=True,
            is_approved=True,
            is_verified=True,
            is_permanent_active=False,
            access_expires_at=_utc_now_naive() + timedelta(hours=24),
            last_login_at=_utc_now_naive(),
        )
        db.add(user)
        db.flush()

    role_obj = db.get(Role, user.role_id)
    _ensure_user_profile_and_member(db, user, role_obj.code if role_obj else "student")

    now = _utc_now_naive()
    sess = UserSession(
        session_id=generate_session_id(),
        user_id=user.id,
        refresh_token_hash="pending",
        user_agent=request.headers.get("user-agent", "")[:250],
        ip_address=request.client.host if request.client else None,
        is_revoked=False,
        last_seen_at=now,
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(sess)
    db.flush()

    summary = _build_user_summary(user, db)
    tok_payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": summary.role_code,
        "sid": sess.session_id,
    }
    cb_access = create_access_token(tok_payload)
    cb_refresh = create_refresh_token(tok_payload)
    sess.refresh_token_hash = hash_token(cb_refresh)

    log_audit(db, user=user, action="auth.google_oauth", module="authentication", status="success", request=request)
    db.commit()
    db.refresh(user)

    exchange_code = create_signed_ephemeral_token(
        {"sub": str(user.id), "sid": sess.session_id},
        token_type="oauth_exchange",
        expires_minutes=2,
    )
    if state_payload.get("app_client") == "android":
        deep_link = f"egranthakya://auth?{urlencode({'oauth_code': exchange_code})}"
        safe_link = html.escape(deep_link, quote=True)
        bridge_html = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Returning to e-Granthakya...</title>"
            "<style>body{font-family:Arial,sans-serif;background:#06101F;color:#fff;"
            "display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;text-align:center;padding:24px;}"
            ".card{max-width:360px;background:#0A192F;border:1px solid #C9A227;border-radius:16px;padding:28px;}"
            "a.btn{display:inline-block;margin-top:16px;padding:12px 24px;background:#1D4ED8;color:#fff;"
            "text-decoration:none;border-radius:10px;font-weight:700;}</style></head><body>"
            "<div class='card'><h2 style='color:#C9A227;margin:0 0 8px;'>Sign-In Successful</h2>"
            "<p style='color:#CBD5E1;font-size:14px;'>Returning you to the e-Granthakya app...</p>"
            f"<a class='btn' href='{safe_link}'>Open e-Granthakya App</a></div>"
            f"<script>window.location.replace({json.dumps(deep_link)});</script></body></html>"
        )
        # Do NOT store auth cookies in external Chrome; WebView completes session via /google/exchange
        resp = HTMLResponse(content=bridge_html, status_code=200)
        resp.delete_cookie("eg_oauth_state", path="/")
        return resp

    resp = RedirectResponse(url=f"/login.html?{urlencode({'oauth_code': exchange_code})}", status_code=302)
    resp.delete_cookie("eg_oauth_state", path="/")
    _set_auth_cookies(resp, cb_access, cb_refresh)
    return resp


@router.post("/google/exchange", response_model=TokenResponse)
def google_oauth_exchange(
    payload: GoogleExchangeRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    data = decode_token(payload.code)
    if data.get("type") != "oauth_exchange":
        raise HTTPException(status_code=401, detail="Invalid OAuth exchange code")
    user_id = int(data["sub"])
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User account unavailable")
    existing_sess = None
    if data.get("sid"):
        existing_sess = validate_active_session(db, data.get("sid"), user_id)
    return _issue_session_response(user, db, response, request=request, existing_session=existing_sess)


@router.get("/me", response_model=UserSummary)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _build_user_summary(current_user, db)


@router.put("/profile", response_model=UserSummary)
def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name:
        current_user.full_name = payload.full_name.strip()
        member = db.query(Member).filter(Member.user_id == current_user.id).first()
        if member:
            member.full_name = current_user.full_name
    if payload.phone is not None:
        current_user.phone = payload.phone.strip() or None
        member = db.query(Member).filter(Member.user_id == current_user.id).first()
        if member:
            member.phone = current_user.phone
    if payload.new_password:
        if not payload.current_password or not verify_password(payload.current_password, current_user.password_hash):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        current_user.password_hash = hash_password(payload.new_password)

    log_audit(db, user=current_user, action="auth.profile_update", module="authentication", request=request)
    db.commit()
    db.refresh(current_user)
    return _build_user_summary(current_user, db)
