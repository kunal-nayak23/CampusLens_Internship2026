from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

# Unknown fields are refused, so a request can never smuggle in `role`, `is_active` or an id.
STRICT = ConfigDict(extra="forbid")


class LoginIn(BaseModel):
    model_config = STRICT
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)
    portal: str | None = Field(None, pattern="^(student|teacher|admin)$",
                               description="Which sign-in form is used. An account of the other role is refused.")


class RegisterIn(BaseModel):
    model_config = STRICT
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)
    full_name: str = Field(min_length=2, max_length=120)
    student_number: str | None = Field(None, max_length=64)
    department: str | None = Field(None, max_length=128)
    year_of_study: str | None = Field(None, max_length=32)


class ForgotIn(BaseModel):
    model_config = STRICT
    email: str = Field(min_length=3, max_length=255)


class ResetIn(BaseModel):
    model_config = STRICT
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=1, max_length=256)


class ProfilePatch(BaseModel):
    model_config = STRICT
    full_name: str | None = Field(None, min_length=2, max_length=120)
    student_number: str | None = Field(None, max_length=64)
    department: str | None = Field(None, max_length=128)
    year_of_study: str | None = Field(None, max_length=32)


class PasswordChangeIn(BaseModel):
    model_config = STRICT
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: str
    student_number: str | None = None
    department: str | None = None
    year_of_study: str | None = None
    created_at: datetime
    last_login_at: datetime | None = None


class SessionOut(BaseModel):
    user: UserOut
    expires_at: int


class MessageOut(BaseModel):
    message: str


class AdminUserOut(UserOut):
    is_active: bool
    has_password: bool = True
    conversations: int = 0
    digests: int = 0
    comparisons: int = 0


class AdminUserPage(BaseModel):
    items: list[AdminUserOut]
    total: int


class ActiveIn(BaseModel):
    model_config = STRICT
    active: bool
    note: str = Field("", max_length=500)
    admin_password: str | None = Field(None, max_length=256,
                                       description="Your own password; required when the target is an administrator.")


class AdminCreateIn(BaseModel):
    model_config = STRICT
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=2, max_length=120)
    admin_password: str = Field(min_length=1, max_length=256, description="Your own password, as confirmation.")


class LinkOut(BaseModel):
    """Shown once to the administrator; only its hash is stored."""
    user: AdminUserOut
    link: str
    expires_minutes: int
