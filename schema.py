from pydantic import BaseModel, ConfigDict

class user(BaseModel):
    username: str
    password: str

class user_output(BaseModel):
    id: int
    username: str
    model_config = ConfigDict(from_attributes=True)

class user_privacy(BaseModel):
    id: int
    username: str
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str
    refresh_token: str | None = None

class RefreshRequest(BaseModel):
    refresh_token: str


class TokenData(BaseModel):
    username: str | None = None
