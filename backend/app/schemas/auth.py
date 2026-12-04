from pydantic import BaseModel


class AuthUserRead(BaseModel):
    id: str
    email: str
    display_name: str | None
