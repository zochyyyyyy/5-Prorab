from pydantic import BaseModel


class Health(BaseModel):
    status: str
    version: str
    model: str
    simulator: str
    now: str  # the app's clock (time machine aware); the UI uses it as "today"
