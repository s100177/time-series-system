from pydantic import BaseModel, Field


class TokenResponse(BaseModel):
    access_token: str = Field(min_length=1)
    token_type: str = "bearer"


class UserClaims(BaseModel):
    sub: str = Field(min_length=1)
    uid: int | None = Field(default=None, gt=0)
    email: str | None = None
    role: str | None = None


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=255)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=255)


class RegisterResponse(BaseModel):
    id: int = Field(gt=0)
    email: str = Field(min_length=1)
    role: str = Field(min_length=1)
    is_active: bool


class CurrentUserResponse(BaseModel):
    id: int = Field(gt=0)
    email: str = Field(min_length=1)
    role: str = Field(min_length=1)
    is_active: bool
