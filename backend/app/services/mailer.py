"""Outgoing email (password resets). Uses only the standard library; configured with SMTP_* in backend/.env."""
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import Settings

logger = logging.getLogger("campuslens.mail")


def send_password_reset(settings: Settings, to: str, link: str) -> None:
    """Runs as a background task: a failure is logged (without the link or the address) and never reaches the caller."""
    msg = EmailMessage()
    msg["Subject"] = "Reset your CampusLens password"
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.set_content(
        "Someone asked to reset the password of your CampusLens account.\n\n"
        f"Open this link within {settings.password_reset_ttl_minutes} minutes to choose a new password:\n{link}\n\n"
        "The link works once. If you did not ask for this, ignore this email: your password stays the same.\n")
    try:
        context = ssl.create_default_context()
        if settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20, context=context)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
        with server:
            if settings.smtp_starttls and settings.smtp_port != 465:
                server.starttls(context=context)
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        logger.error("Password-reset email could not be sent (%s). Check the SMTP_* settings.", type(e).__name__)
