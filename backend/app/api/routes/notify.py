from fastapi import APIRouter, Depends

from app.api.deps import current_user, get_settings
from app.api.schemas.notify import NotifyResult, NotifyTest
from app.core.config import Settings
from app.core.errors import ApiError
from app.notifications.channels import discord

router = APIRouter(tags=["notify"])


@router.post("/notify/test", response_model=NotifyResult, dependencies=[Depends(current_user)])
def notify_test(body: NotifyTest, settings: Settings = Depends(get_settings)) -> dict:
    if not settings.discord_webhook_url:
        raise ApiError(409, "channel_not_configured", "set DISCORD_WEBHOOK_URL to use Discord")
    try:
        discord.send(settings.discord_webhook_url, f"✅ {settings.app_name}: test notification")
    except discord.NotifyError as exc:
        raise ApiError(502, "notify_failed", str(exc)) from exc
    return {"sent": True}
