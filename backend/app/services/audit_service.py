from typing import Any, Optional
from fastapi import Request
from sqlalchemy.orm import Session
from app.models.core import AuditLog, User


def log_audit(
    db: Session,
    action: str,
    module: str,
    user: Optional[User] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[Any] = None,
    details: Optional[dict] = None,
    status: str = "success",
    request: Optional[Request] = None,
    username_override: Optional[str] = None,
) -> AuditLog:
    ip_addr = request.client.host if (request and request.client) else None
    ua = request.headers.get("user-agent", "")[:250] if request else None
    entry = AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else username_override,
        role_code=user.role.code if (user and user.role) else None,
        action=action,
        module=module,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details_json=details,
        ip_address=ip_addr,
        user_agent=ua,
        status=status,
    )
    db.add(entry)
    return entry
