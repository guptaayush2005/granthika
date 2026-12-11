from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import get_db
from app.models.core import LibrarySetting, Role, RolePermission, User
from app.models.membership import Member, MembershipCategory
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserSummary,
)
from app.services.audit_service import log_audit
from app.services.notification_service import send_smtp_email
from app.utils.deps import get_current_user, get_user_permissions
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_code,
    generate_reset_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
settings = get_settings()


def _serialize_user(user: User, db: Session) -> UserSummary:
    member = db.query(Member).filter(Member.user_id == user.id).first()
    return UserSummary(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role_code=user.role.code if user.role else "guest",
        role_name=user.role.name if user.role else "Guest User",
        library_id=user.library_id,
        branch_id=user.branch_id,
        department_id=user.department_id,
        is_active=user.is_active,
        is_approved=user.is_approved,
        permissions=sorted(get_user_permissions(user)),
        member_id=member.id if member else None,
        member_code=member.member_code if member else None,
        last_login_at=user.last_login_at,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .options(joinedload(User.role).joinedload(Role.permissions).joinedload(RolePermission.permission))
        .filter(
            or_(
                User.username == payload.username_or_email.strip(),
                User.email == payload.username_or_email.strip(),
            )
        )
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(
            db,
            action="LOGIN_FAILED",
            module="auth",
            username_override=payload.username_or_email,
            status="failure",
            request=request,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username/email or password")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account is deactivated. Contact Library Admin.")
    if not user.is_approved:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account is awaiting administrator approval.")

    user.last_login_at = datetime.now(timezone.utc).replace(tzinfo=None)
    log_audit(db, action="LOGIN_SUCCESS", module="auth", user=user, entity_type="user", entity_id=user.id, request=request)
    db.commit()

    token_data = {"sub": str(user.id), "username": user.username, "role": user.role.code}
    return TokenResponse(
        access_token=create_access_token(token_data),
        refresh_token=create_refresh_token(token_data),
        user=_serialize_user(user, db),
    )


@router.post("/register")
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    if db.query(User).filter(or_(User.username == payload.username, User.email == payload.email)).first():
        raise HTTPException(status_code=400, detail="Username or email already exists")

    role = db.query(Role).filter(Role.code == payload.role_code).first()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role selected")

    approval_setting = db.query(LibrarySetting).filter(LibrarySetting.setting_key == "require_user_approval").first()
    require_approval = (approval_setting.setting_value.lower() == "true") if approval_setting else True

    user = User(
        username=payload.username.strip(),
        email=payload.email.strip().lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        role_id=role.id,
        library_id=1,
        branch_id=1,
        department_id=payload.department_id,
        is_active=True,
        is_approved=not require_approval,
        is_verified=True,
    )
    db.add(user)
    db.flush()

    # Auto-create pending or active membership profile for self-registered users
    cat_code = {"faculty": "FACULTY", "guest": "GUEST"}.get(payload.role_code, "UG_STUDENT")
    cat = db.query(MembershipCategory).filter(MembershipCategory.code == cat_code).first()
    if cat:
        from datetime import date
        today = date.today()
        member = Member(
            user_id=user.id,
            member_code=generate_code("MEM"),
            barcode=generate_code("MBR").replace("-", ""),
            category_id=cat.id,
            library_id=1,
            branch_id=1,
            department_id=payload.department_id,
            full_name=user.full_name,
            enrollment_number=payload.enrollment_number,
            course=payload.course,
            email=user.email,
            phone=user.phone,
            issue_date=today,
            expiry_date=today + timedelta(days=cat.validity_months * 30),
            status="active" if user.is_approved else "pending",
        )
        db.add(member)

    log_audit(db, action="USER_REGISTERED", module="auth", user=user, entity_type="user", entity_id=user.id, request=request)
    db.commit()

    return {
        "message": "Registration submitted. Awaiting administrator approval." if require_approval else "Registration successful. You may now log in.",
        "user_id": user.id,
        "is_approved": user.is_approved,
    }


@router.post("/refresh")
def refresh_token(refresh_token: str, db: Session = Depends(get_db)):
    payload = decode_token(refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user_id = payload.get("sub")
    user = db.query(User).options(joinedload(User.role)).filter(User.id == int(user_id)).first()
    if not user or not user.is_active or not user.is_approved:
        raise HTTPException(status_code=401, detail="Account unavailable")
    token_data = {"sub": str(user.id), "username": user.username, "role": user.role.code}
    return {"access_token": create_access_token(token_data), "token_type": "bearer"}


@router.post("/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log_audit(db, action="LOGOUT", module="auth", user=user, entity_type="user", entity_id=user.id, request=request)
    db.commit()
    return {"message": "Logged out successfully"}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user:
        return {"message": "If that email exists in our records, password reset instructions have been issued."}

    token = generate_reset_token()
    user.password_reset_token = token
    user.password_reset_expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(
        minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES
    )
    log_audit(db, action="PASSWORD_RESET_REQUESTED", module="auth", user=user, request=request)
    db.commit()

    send_smtp_email(
        to_email=user.email,
        subject="[GRANTHIKA] Password Reset Token",
        body_text=f"Hello {user.full_name},\n\nYour password reset token is:\n{token}\n\nThis token expires in {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes.",
    )
    resp = {"message": "If that email exists in our records, password reset instructions have been issued."}
    if settings.APP_DEBUG:
        resp["dev_reset_token"] = token
    return resp


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    user = db.query(User).filter(User.password_reset_token == payload.token).first()
    if not user or not user.password_reset_expires_at or user.password_reset_expires_at < now:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token")

    user.password_hash = hash_password(payload.new_password)
    user.password_reset_token = None
    user.password_reset_expires_at = None
    log_audit(db, action="PASSWORD_RESET_COMPLETED", module="auth", user=user, request=request)
    db.commit()
    return {"message": "Password reset successfully. Please sign in with your new password."}


@router.get("/me", response_model=UserSummary)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_user(user, db)


@router.put("/profile", response_model=UserSummary)
def update_profile(payload: ProfileUpdateRequest, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.full_name:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone
    if payload.department_id is not None:
        user.department_id = payload.department_id
    if payload.new_password:
        if not payload.current_password or not verify_password(payload.current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        user.password_hash = hash_password(payload.new_password)

    member = db.query(Member).filter(Member.user_id == user.id).first()
    if member:
        member.full_name = user.full_name
        if payload.phone is not None:
            member.phone = payload.phone

    log_audit(db, action="PROFILE_UPDATED", module="auth", user=user, entity_type="user", entity_id=user.id, request=request)
    db.commit()
    db.refresh(user)
    return _serialize_user(user, db)
