from pydantic import BaseModel, Field


class Credentials(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class Me(BaseModel):
    id: int
    email: str
    is_admin: bool
    courses: list[str]
    portals_connected: bool = False


class SubscriptionCourse(BaseModel):
    code: str
    name: str
    has_source: bool
    subscribed: bool


class SubscriptionList(BaseModel):
    courses: list[SubscriptionCourse]


class SubscriptionUpdate(BaseModel):
    courses: list[str]
