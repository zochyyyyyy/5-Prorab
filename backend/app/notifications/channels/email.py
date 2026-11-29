"""E-mail over SMTP (SMTP_* in .env), plain text."""

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from app.core.config import Settings


class NotifyError(RuntimeError):
    pass


def configured(settings: Settings) -> bool:
    return bool(settings.smtp_host and (settings.smtp_from or settings.smtp_user))


def _sender(settings: Settings) -> str:
    return settings.smtp_from or settings.smtp_user


def _message(settings: Settings, to: str, subject: str, text: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = _sender(settings)
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    domain = parseaddr(_sender(settings))[1].rpartition("@")[2] or None
    msg["Message-ID"] = make_msgid(domain=domain)
    msg.set_content(text.replace("**", ""))
    return msg


def _connect(settings: Settings) -> smtplib.SMTP:
    timeout = settings.smtp_timeout_s
    if settings.smtp_ssl or settings.smtp_port == 465:
        return smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=timeout,
            context=ssl.create_default_context(),
        )
    server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=timeout)
    if settings.smtp_starttls:
        try:
            server.starttls(context=ssl.create_default_context())
        except BaseException:
            server.close()
            raise
    return server


def send(settings: Settings, to: str, subject: str, text: str) -> None:
    if not configured(settings):
        raise NotifyError("e-mail is not set up on this server (SMTP_HOST in .env)")
    try:
        msg = _message(settings, to, subject, text)
    except ValueError as exc:  # e.g. a line break in the address: never a header injection
        raise NotifyError("the e-mail address is not valid") from exc
    try:
        with _connect(settings) as server:
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise NotifyError("the SMTP server refused the login (SMTP_USER / SMTP_PASSWORD)") from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise NotifyError(f"the e-mail could not be sent: {type(exc).__name__}") from exc
