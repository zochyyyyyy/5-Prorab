"""Discord channel webhook (https://discord.com/developers/docs/resources/webhook)."""

import httpx

MAX_CONTENT = 2000  # Discord limit per message


class NotifyError(RuntimeError):
    pass


def send(webhook_url: str, content: str, timeout: float = 10) -> None:
    try:
        resp = httpx.post(webhook_url, json={"content": content[:MAX_CONTENT]}, timeout=timeout)
    except httpx.HTTPError as exc:
        raise NotifyError(f"Discord is unreachable: {type(exc).__name__}") from exc
    if resp.status_code >= 300:
        raise NotifyError(f"Discord refused the message (HTTP {resp.status_code})")
