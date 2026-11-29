from typing import Literal

from pydantic import BaseModel


class NotifyTest(BaseModel):
    channel: Literal["discord"]


class NotifyResult(BaseModel):
    sent: bool


class DiscordStatus(BaseModel):
    connected: bool


class DiscordConnect(BaseModel):
    webhook_url: str


class ExampleReminder(BaseModel):
    sent: bool
    text: str
