import sqlite3

from fastapi import APIRouter, Depends

from app.api.deps import current_user, get_db, get_settings
from app.api.schemas.notify import (
    DiscordConnect,
    DiscordStatus,
    EmailStatus,
    ExampleReminder,
    NotifyResult,
    NotifyTest,
)
from app.core import clock
from app.core.config import Settings
from app.core.errors import ApiError
from app.notifications import (
    WEBHOOK_RE,
    deliver,
    email_on,
    example_reminder,
    set_email,
    set_webhook,
    webhook,
)
from app.notifications.channels import discord, email
from app.services import tasks as task_views
from app.services.accounts import User

router = APIRouter(tags=["notify"])


@router.get("/notify/discord", response_model=DiscordStatus)
def discord_status(
    user: User = Depends(current_user), conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    return {"connected": webhook(conn, user.id) is not None}


@router.put("/notify/discord", response_model=DiscordStatus)
def connect_discord(
    body: DiscordConnect,
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """The webhook of a Discord channel (Channel settings → Integrations → Webhooks)."""
    url = body.webhook_url.strip()
    if not WEBHOOK_RE.match(url):
        raise ApiError(
            422,
            "invalid_webhook",
            "paste a Discord webhook URL (https://discord.com/api/webhooks/…)",
        )
    try:
        discord.send(
            url, f"✅ {settings.app_name} is connected. Changes in your courses land here."
        )
    except discord.NotifyError as exc:
        raise ApiError(502, "notify_failed", str(exc)) from exc
    set_webhook(conn, user.id, url)
    return {"connected": True}


@router.delete("/notify/discord", response_model=DiscordStatus)
def disconnect_discord(
    user: User = Depends(current_user), conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    set_webhook(conn, user.id, None)
    return {"connected": False}


@router.post("/notify/test", response_model=NotifyResult)
def notify_test(
    body: NotifyTest,
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    text = f"✅ {settings.app_name}: test notification"
    try:
        if body.channel == "email":
            if not email_on(conn, user.id):
                raise ApiError(409, "channel_not_configured", "turn on e-mail first")
            email.send(settings, user.email, text, text)
        else:
            url = webhook(conn, user.id) or settings.discord_webhook_url
            if not url:
                raise ApiError(409, "channel_not_configured", "connect Discord first")
            discord.send(url, text)
    except (discord.NotifyError, email.NotifyError) as exc:
        raise ApiError(502, "notify_failed", str(exc)) from exc
    return {"sent": True}


@router.post("/notify/example", response_model=ExampleReminder)
def notify_example(
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """A reminder for the user's next deadline, sent now (demo: no need to wait for its time)."""
    text = example_reminder(settings.app_name, task_views.list_tasks(conn, user), clock.now())
    if text is None:
        raise ApiError(409, "nothing_due", "no open task with a deadline ahead")
    errors: list[str] = []
    channels = deliver(conn, settings, user.id, text, errors)
    if errors and not channels:  # every connected channel failed: say why, not "sent nowhere"
        raise ApiError(502, "notify_failed", "; ".join(errors))
    return {"sent": bool(channels), "channels": channels, "text": text}


def _email_status(conn: sqlite3.Connection, settings: Settings, user: User) -> dict:
    available = email.configured(settings) and "@" in user.email
    return {"connected": email_on(conn, user.id), "address": user.email, "available": available}


@router.get("/notify/email", response_model=EmailStatus)
def email_status(
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    return _email_status(conn, settings, user)


@router.put("/notify/email", response_model=EmailStatus)
def connect_email(
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """E-mails go to the address of the account; a welcome e-mail checks that it works."""
    if "@" not in user.email:
        raise ApiError(422, "no_email", "this account has no e-mail address")
    try:
        email.send(
            settings,
            user.email,
            f"{settings.app_name}: e-mail notifications are on",
            f"✅ {settings.app_name} is connected. Changes in your courses will arrive here.",
        )
    except email.NotifyError as exc:
        raise ApiError(502, "notify_failed", str(exc)) from exc
    set_email(conn, user.id, True)
    return _email_status(conn, settings, user)


@router.delete("/notify/email", response_model=EmailStatus)
def disconnect_email(
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    set_email(conn, user.id, False)
    return _email_status(conn, settings, user)
