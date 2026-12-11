import smtplib
from email.message import EmailMessage
from typing import Optional
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import Notification

settings = get_settings()


def send_smtp_email(to_email: str, subject: str, body_text: str, body_html: Optional[str] = None) -> tuple[bool, Optional[str]]:
    if not settings.SMTP_ENABLED or not settings.SMTP_HOST or not to_email:
        return False, "SMTP disabled or missing recipient"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
    msg["To"] = to_email
    msg.set_content(body_text)
    if body_html:
        msg.add_alternative(body_html, subtype="html")

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return True, None
    except Exception as exc:
        return False, str(exc)[:250]


def create_notification(
    db: Session,
    notification_type: str,
    title: str,
    message: str,
    user_id: Optional[int] = None,
    member_id: Optional[int] = None,
    email_to: Optional[str] = None,
    channel: str = "both",
) -> Notification:
    email_sent = False
    email_error = None
    if channel in ("email", "both") and email_to and settings.SMTP_ENABLED:
        email_sent, email_error = send_smtp_email(
            to_email=email_to,
            subject=f"[GRANTHIKA] {title}",
            body_text=message,
        )

    notif = Notification(
        user_id=user_id,
        member_id=member_id,
        notification_type=notification_type,
        title=title,
        message=message,
        channel=channel,
        email_to=email_to,
        email_sent=email_sent,
        email_error=email_error,
    )
    db.add(notif)
    return notif
