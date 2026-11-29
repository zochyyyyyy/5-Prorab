"""E-mail over SMTP (SMTP_* in .env), plain text."""

import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import Settings


class NotifyError(RuntimeError):
    pass


def configured(settings: Settings) -> bool:
    return bool(settings.smtp_host and (settings.smtp_from or settings.smtp_user))


def send(settings: Settings, to: str, subject: str, text: str) -> None:
    if not configured(settings):
        raise NotifyError("e-mail is not set up on this server (SMTP_HOST in .env)")
    msg = EmailMessage()
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text.replace("**", ""))
    try:
        if settings.smtp_port == 465:
            server: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.smtp_host, 465, timeout=15, context=ssl.create_default_context()
            )
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
        with server:
            if settings.smtp_port != 465 and settings.smtp_starttls:
                server.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        raise NotifyError(f"the e-mail could not be sent: {type(exc).__name__}") from exc
