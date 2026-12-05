from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=3)


class UserProfile(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: str
    shop_id: int
    customer_id: int | None = None
    customer_code: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile
