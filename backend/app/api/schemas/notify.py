from typing import Literal

from pydantic import BaseModel


class NotifyTest(BaseModel):
    channel: Literal["discord"]


class NotifyResult(BaseModel):
    sent: bool
