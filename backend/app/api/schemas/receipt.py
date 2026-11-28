from typing import Literal

from pydantic import BaseModel


class ReceiptItem(BaseModel):
    label: str
    value: float
    unit: str
    kind: Literal["measured", "estimated", "simulated"]


class Receipt(BaseModel):
    items: list[ReceiptItem]
