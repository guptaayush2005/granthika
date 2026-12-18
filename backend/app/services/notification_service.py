import smtplib
from email.message import EmailMessage
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import Notification

settings = get_settings()


def _send_via_brevo(to_email: str, subject: str, body_text: str, body_html: Optional[str]) -> tuple[bool, Optional[str]]:
    sender_email = settings.SMTP_FROM_EMAIL or settings.SMTP_USERNAME
    if not sender_email:
        return False, "SMTP_FROM_EMAIL is required for Brevo email delivery"
    payload = {
        "sender": {"name": settings.SMTP_FROM_NAME or "GRANTHIKA", "email": sender_email},
        "to": [{"email": to_email}],
        "subject": subject,
        "textContent": body_text,
    }
    if body_html:
        payload["htmlContent"] = body_html
    try:
        res = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.BREVO_API_KEY, "Content-Type": "application/json"},
            json=payload,
            timeout=12.0,
        )
        if 200 <= res.status_code < 300:
            return True, None
        return False, f"Brevo API error ({res.status_code}): {res.text[:180]}"
    except Exception as exc:
        return False, f"Brevo request failed: {str(exc)[:180]}"


def _send_via_webhook(to_email: str, subject: str, body_text: str, body_html: Optional[str]) -> tuple[bool, Optional[str]]:
    payload = {
        "secret": settings.EMAIL_WEBHOOK_SECRET or "",
        "to": to_email,
        "subject": subject,
        "text": body_text,
        "html": body_html or body_text,
        "from_name": settings.SMTP_FROM_NAME or "GRANTHIKA",
    }
    try:
        res = httpx.post(settings.EMAIL_WEBHOOK_URL, json=payload, follow_redirects=True, timeout=15.0)
        if 200 <= res.status_code < 300:
            return True, None
        return False, f"Email webhook error ({res.status_code}): {res.text[:180]}"
    except Exception as exc:
        return False, f"Email webhook failed: {str(exc)[:180]}"


def send_smtp_email(to_email: str, subject: str, body_text: str, body_html: Optional[str] = None) -> tuple[bool, Optional[str]]:
    if not to_email:
        return False, "Recipient email address is missing"

    if settings.BREVO_API_KEY:
        return _send_via_brevo(to_email, subject, body_text, body_html)

    if settings.EMAIL_WEBHOOK_URL:
        return _send_via_webhook(to_email, subject, body_text, body_html)

    if not settings.SMTP_ENABLED or not settings.SMTP_HOST:
        return False, "Email delivery is not configured yet (set BREVO_API_KEY, EMAIL_WEBHOOK_URL, or SMTP_ENABLED=true)"

    from_addr = settings.SMTP_FROM_EMAIL or settings.SMTP_USERNAME or "library@institution.edu"
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.SMTP_FROM_NAME} <{from_addr}>"
    msg["To"] = to_email
    msg.set_content(body_text)
    if body_html:
        msg.add_alternative(body_html, subtype="html")

    try:
        if int(settings.SMTP_PORT) == 465:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
        else:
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
    if channel in ("email", "both") and email_to and (settings.SMTP_ENABLED or settings.BREVO_API_KEY or settings.EMAIL_WEBHOOK_URL):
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
