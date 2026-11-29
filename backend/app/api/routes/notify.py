import sqlite3

from fastapi import APIRouter, Depends

from app.api.deps import current_user, get_db, get_settings
from app.api.schemas.notify import DiscordConnect, DiscordStatus, NotifyResult, NotifyTest
from app.core.config import Settings
from app.core.errors import ApiError
from app.notifications import WEBHOOK_RE, set_webhook, webhook
from app.notifications.channels import discord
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
    url = webhook(conn, user.id) or settings.discord_webhook_url
    if not url:
        raise ApiError(409, "channel_not_configured", "connect Discord first")
    try:
        discord.send(url, f"✅ {settings.app_name}: test notification")
    except discord.NotifyError as exc:
        raise ApiError(502, "notify_failed", str(exc)) from exc
    return {"sent": True}
