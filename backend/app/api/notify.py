from fastapi import APIRouter, Depends

from app.api.deps import get_settings
from app.api.errors import ApiError
from app.api.schemas import NotifyResult, NotifyTest
from app.config import Settings
from app.notify import discord

router = APIRouter(tags=["notify"])


@router.post("/notify/test", response_model=NotifyResult)
def notify_test(body: NotifyTest, settings: Settings = Depends(get_settings)) -> dict:
    if not settings.discord_webhook_url:
        raise ApiError(409, "channel_not_configured", "set DISCORD_WEBHOOK_URL to use Discord")
    try:
        discord.send(settings.discord_webhook_url, f"✅ {settings.app_name}: test notification")
    except discord.NotifyError as exc:
        raise ApiError(502, "notify_failed", str(exc)) from exc
    return {"sent": True}
