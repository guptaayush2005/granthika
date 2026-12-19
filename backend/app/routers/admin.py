from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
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
from app.models.membership import Member
from app.models.personal import UserProfile, UserSession
from app.schemas.auth import AdminActivateUserRequest, AdminCreateUserRequest, CleanResetRequest
from app.schemas.operations import SettingUpdateRequest
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.services.seed_service import clean_reset_database, seed_fresh_real_library_data
from app.utils.deps import ADMIN_ROLES, get_current_user, require_roles
from app.utils.security import hash_password

router = APIRouter(prefix="/api/admin", tags=["Administration & RBAC"])


@router.get("/users")
def list_users(
    q: Optional[str] = None,
    role_code: Optional[str] = None,
    is_approved: Optional[bool] = None,
    user: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    query = db.query(User).options(
        joinedload(User.role),
        joinedload(User.personal_profile),
        joinedload(User.member_profile),
    )
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(User.username.ilike(like), User.full_name.ilike(like), User.email.ilike(like)))
    if role_code:
        query = query.join(Role).filter(Role.code == role_code)
    if is_approved is not None:
        query = query.filter(User.is_approved == is_approved)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    session_counts = dict(
        db.query(UserSession.user_id, func.count(UserSession.id))
        .filter(UserSession.is_revoked.is_(False), UserSession.expires_at > now)
        .group_by(UserSession.user_id)
        .all()
    )

    rows = query.order_by(User.created_at.desc()).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "full_name": u.full_name,
            "phone": u.phone,
            "roll_number": (u.personal_profile.roll_number if u.personal_profile else None) or (u.member_profile.enrollment_number if u.member_profile else None),
            "branch_name": (u.personal_profile.branch_name if u.personal_profile else None) or (u.member_profile.course if u.member_profile else None),
            "academic_year": (u.personal_profile.academic_year if u.personal_profile else None) or (u.member_profile.designation if u.member_profile else None),
            "role_code": u.role.code if u.role else None,
            "role_name": u.role.name if u.role else None,
            "department_id": u.department_id,
            "branch_id": u.branch_id,
            "is_active": u.is_active,
            "is_approved": u.is_approved,
            "is_verified": u.is_verified,
            "is_permanent_active": getattr(u, "is_permanent_active", True),
            "access_expires_at": getattr(u, "access_expires_at", None),
            "active_sessions_count": int(session_counts.get(u.id, 0)),
            "last_login_at": u.last_login_at,
            "created_at": u.created_at,
        }
        for u in rows
    ]


@router.post("/users", status_code=201)
def create_user(
    payload: AdminCreateUserRequest,
    request: Request,
    admin: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(or_(User.username == payload.username, User.email == payload.email)).first():
        raise HTTPException(status_code=400, detail="Username or email already exists")

    role = db.query(Role).filter(Role.code == payload.role_code).first()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role code")
    if role.code == "super_admin" and admin.role.code != "super_admin":
        raise HTTPException(status_code=403, detail="Only Super Admin can create Super Admin accounts")

    new_user = User(
        username=payload.username.strip(),
        email=payload.email.strip().lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        role_id=role.id,
        library_id=payload.library_id,
        branch_id=payload.branch_id,
        department_id=payload.department_id,
        is_active=payload.is_active,
        is_approved=payload.is_approved,
        is_verified=True,
        is_permanent_active=True,
        access_expires_at=None,
    )
    db.add(new_user)
    db.flush()
    log_audit(db, action="USER_CREATED", module="admin", user=admin, entity_type="user", entity_id=new_user.id, request=request)
    db.commit()
    return {"id": new_user.id, "username": new_user.username, "role_code": role.code}


@router.put("/users/{user_id}/approve")
def approve_user(
    user_id: int,
    approve: bool = True,
    request: Request = None,
    admin: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.is_approved = approve
    member = db.query(Member).filter(Member.user_id == target.id).first()
    if member and approve and member.status == "pending":
        member.status = "active"
    log_audit(db, action="USER_APPROVAL_UPDATED", module="admin", user=admin, entity_type="user", entity_id=user_id, details={"approved": approve}, request=request)
    db.commit()
    return {"id": target.id, "is_approved": target.is_approved}


@router.put("/users/{user_id}/toggle-active")
def toggle_user_active(
    user_id: int,
    request: Request,
    admin: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
    target.is_active = not target.is_active
    log_audit(db, action="USER_STATUS_TOGGLED", module="admin", user=admin, entity_type="user", entity_id=user_id, details={"is_active": target.is_active}, request=request)
    db.commit()
    return {"id": target.id, "is_active": target.is_active}


@router.post("/users/{user_id}/activate")
def activate_user_with_timeline(
    user_id: int,
    payload: AdminActivateUserRequest,
    request: Request,
    admin: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    target.is_active = True
    target.is_approved = True
    target.is_verified = True

    if payload.mode == "permanent":
        target.is_permanent_active = True
        target.access_expires_at = None
        timeline_label = "Lifetime / Permanent (Always Active)"
    elif payload.mode == "hours":
        target.is_permanent_active = False
        target.access_expires_at = now + timedelta(hours=int(payload.duration_value or 24))
        timeline_label = f"{payload.duration_value} Hour(s) (until {target.access_expires_at.strftime('%d %b %Y %H:%M UTC')})"
    else:
        target.is_permanent_active = False
        target.access_expires_at = now + timedelta(days=int(payload.duration_value or 30))
        timeline_label = f"{payload.duration_value} Day(s) (until {target.access_expires_at.strftime('%d %b %Y')})"

    member = db.query(Member).filter(Member.user_id == target.id).first()
    if member:
        member.status = "active"
        if payload.mode == "permanent":
            member.expiry_date = (now + timedelta(days=3650)).date()
        elif payload.mode == "days" and target.access_expires_at:
            member.expiry_date = target.access_expires_at.date()

    create_notification(
        db,
        user_id=target.id,
        title="Library Account Activated",
        message=f"Your GRANTHIKA account has been activated by Admin. Validity: {timeline_label}.",
        notification_type="system",
        email_to=target.email,
    )
    log_audit(
        db,
        action="USER_ACTIVATED_TIMELINE",
        module="admin",
        user=admin,
        entity_type="user",
        entity_id=user_id,
        details={"mode": payload.mode, "duration_value": payload.duration_value, "access_expires_at": str(target.access_expires_at)},
        request=request,
    )
    db.commit()
    return {
        "id": target.id,
        "is_active": target.is_active,
        "is_approved": target.is_approved,
        "is_permanent_active": target.is_permanent_active,
        "access_expires_at": target.access_expires_at,
        "message": f"Account activated: {timeline_label}",
    }


@router.get("/users/{user_id}/sessions")
def list_user_sessions(
    user_id: int,
    admin: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    sessions = (
        db.query(UserSession)
        .filter(UserSession.user_id == user_id, UserSession.is_revoked.is_(False), UserSession.expires_at > now)
        .order_by(UserSession.last_seen_at.desc())
        .all()
    )
    return {
        "user_id": user_id,
        "username": target.username,
        "active_count": len(sessions),
        "sessions": [
            {
                "session_id": s.session_id,
                "user_agent": s.user_agent,
                "ip_address": s.ip_address,
                "last_seen_at": s.last_seen_at,
                "expires_at": s.expires_at,
                "created_at": s.created_at,
            }
            for s in sessions
        ],
    }


@router.post("/users/{user_id}/terminate-session")
def terminate_user_sessions(
    user_id: int,
    request: Request,
    admin: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    target = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == user_id)
        .first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.role and target.role.code == "super_admin" and admin.role.code != "super_admin":
        raise HTTPException(status_code=403, detail="Only Super Admin can terminate a Super Admin session")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    active_sessions = (
        db.query(UserSession)
        .filter(UserSession.user_id == user_id, UserSession.is_revoked.is_(False))
        .all()
    )
    for sess in active_sessions:
        sess.is_revoked = True
        sess.revoked_reason = "admin_terminated"
        sess.revoked_by = admin.id
        sess.revoked_at = now

    revoked_count = len(active_sessions)
    log_audit(
        db,
        action="SESSION_TERMINATED_BY_ADMIN",
        module="admin",
        user=admin,
        entity_type="user",
        entity_id=user_id,
        details={"target_username": target.username, "revoked_sessions": revoked_count},
        request=request,
    )
    db.commit()
    return {
        "id": target.id,
        "username": target.username,
        "revoked_sessions": revoked_count,
        "message": (
            f"Terminated {revoked_count} active session(s) for {target.full_name}."
            if revoked_count > 0
            else f"No active sessions found for {target.full_name}. Any existing tokens remain invalid."
        ),
    }


@router.put("/users/{user_id}/role")
def change_user_role(
    user_id: int,
    role_code: str,
    request: Request,
    admin: User = Depends(require_roles(("super_admin",))),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    role = db.query(Role).filter(Role.code == role_code).first()
    if not target or not role:
        raise HTTPException(status_code=404, detail="User or role not found")
    target.role_id = role.id
    log_audit(db, action="USER_ROLE_CHANGED", module="admin", user=admin, entity_type="user", entity_id=user_id, details={"role_code": role_code}, request=request)
    db.commit()
    return {"id": target.id, "role_code": role.code}


@router.get("/roles")
def list_roles(user: User = Depends(require_roles(ADMIN_ROLES)), db: Session = Depends(get_db)):
    roles = db.query(Role).options(joinedload(Role.permissions).joinedload(RolePermission.permission)).all()
    return [
        {
            "id": r.id,
            "code": r.code,
            "name": r.name,
            "description": r.description,
            "permissions": [rp.permission.code for rp in r.permissions if rp.permission],
        }
        for r in roles
    ]


@router.get("/permissions")
def list_permissions(user: User = Depends(require_roles(ADMIN_ROLES)), db: Session = Depends(get_db)):
    return db.query(Permission).order_by(Permission.module, Permission.code).all()


@router.put("/roles/{role_id}/permissions")
def update_role_permissions(
    role_id: int,
    permission_codes: List[str],
    request: Request,
    admin: User = Depends(require_roles(("super_admin",))),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    db.query(RolePermission).filter(RolePermission.role_id == role_id).delete()
    perms = db.query(Permission).filter(Permission.code.in_(permission_codes)).all()
    for p in perms:
        db.add(RolePermission(role_id=role_id, permission_id=p.id))
    log_audit(db, action="ROLE_PERMISSIONS_UPDATED", module="admin", user=admin, entity_type="role", entity_id=role_id, details={"permissions": permission_codes}, request=request)
    db.commit()
    return {"role_id": role_id, "permissions": [p.code for p in perms]}


@router.get("/organization")
def get_organization_structure(db: Session = Depends(get_db)):
    return {
        "libraries": db.query(Library).all(),
        "branches": db.query(Branch).all(),
        "departments": db.query(Department).all(),
    }


@router.post("/branches", status_code=201)
def create_branch(
    code: str,
    name: str,
    location: Optional[str] = None,
    library_id: int = 1,
    admin: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    if db.query(Branch).filter(Branch.code == code).first():
        raise HTTPException(status_code=400, detail="Branch code already exists")
    branch = Branch(library_id=library_id, code=code.upper(), name=name, location=location)
    db.add(branch)
    db.commit()
    db.refresh(branch)
    return branch


@router.post("/departments", status_code=201)
def create_department(
    code: str,
    name: str,
    head_name: Optional[str] = None,
    email: Optional[str] = None,
    library_id: int = 1,
    admin: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    if db.query(Department).filter(Department.code == code).first():
        raise HTTPException(status_code=400, detail="Department code already exists")
    dept = Department(library_id=library_id, code=code.upper(), name=name, head_name=head_name, email=email)
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return dept


@router.get("/audit-logs")
def get_audit_logs(
    module: Optional[str] = None,
    limit: int = Query(default=100, le=500),
    user: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if module:
        q = q.filter(AuditLog.module == module)
    return q.order_by(AuditLog.created_at.desc()).limit(limit).all()


@router.get("/settings")
def list_settings(user: User = Depends(require_roles(("super_admin", "library_admin", "librarian"))), db: Session = Depends(get_db)):
    return db.query(LibrarySetting).order_by(LibrarySetting.setting_group, LibrarySetting.setting_key).all()


@router.put("/settings/{setting_key}")
def update_setting(
    setting_key: str,
    payload: SettingUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles(ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    setting = db.query(LibrarySetting).filter(LibrarySetting.setting_key == setting_key).first()
    if not setting:
        setting = LibrarySetting(setting_key=setting_key, setting_value=payload.setting_value, description=payload.description, updated_by=admin.id)
        db.add(setting)
    else:
        setting.setting_value = payload.setting_value
        if payload.description is not None:
            setting.description = payload.description
        setting.updated_by = admin.id
    log_audit(db, action="SETTING_UPDATED", module="settings", user=admin, entity_type="setting", entity_id=setting_key, details={"value": payload.setting_value}, request=request)
    db.commit()
    db.refresh(setting)
    return setting


@router.post("/system/clean-reset")
def system_clean_reset(
    payload: CleanResetRequest,
    request: Request,
    admin: User = Depends(require_roles(("super_admin",))),
    db: Session = Depends(get_db),
):
    if payload.confirm.strip() != "CLEAR_ALL_DATA":
        raise HTTPException(status_code=400, detail="Confirmation text must match CLEAR_ALL_DATA")
    counts = clean_reset_database(db, keep_user_id=admin.id)
    log_audit(
        db,
        action="SYSTEM_CLEAN_RESET",
        module="admin",
        user=admin,
        details=counts,
        request=request,
    )
    db.commit()
    return {
        "message": "Database cleaned cleanly. Only Super Admin & system configuration remain.",
        "deleted": counts,
    }


@router.post("/system/seed-fresh")
def system_seed_fresh(
    payload: CleanResetRequest,
    request: Request,
    admin: User = Depends(require_roles(("super_admin",))),
    db: Session = Depends(get_db),
):
    if payload.confirm.strip() != "SEED_REAL_DATA":
        raise HTTPException(status_code=400, detail="Confirmation text must match SEED_REAL_DATA")
    summary = seed_fresh_real_library_data(db, reset_first=True)
    log_audit(
        db,
        action="SYSTEM_SEED_FRESH",
        module="admin",
        details=summary,
        request=request,
    )
    db.commit()
    return {
        "message": "Fresh real Open Library catalog, journals, digital resources, and portal accounts populated!",
        "summary": summary,
    }
