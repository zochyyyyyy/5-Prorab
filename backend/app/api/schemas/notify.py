from typing import Literal

from pydantic import BaseModel


class NotifyTest(BaseModel):
    channel: Literal["discord", "email"] = "discord"


class NotifyResult(BaseModel):
    sent: bool


class DiscordStatus(BaseModel):
    connected: bool


class DiscordConnect(BaseModel):
    webhook_url: str


class EmailStatus(BaseModel):
    connected: bool
    address: str
    available: bool  # SMTP is set up on the server and the account has a real address


class ExampleReminder(BaseModel):
    sent: bool
    channels: list[str]
    text: str
