import enum
import re
from datetime import datetime

from pydantic import EmailStr, Field, field_validator
from sqlalchemy import DateTime, Enum, String
from sqlalchemy.orm import Mapped, mapped_column

from config.db import Base, utcnow
from lib.tipos import ORM, Phone, Strict


class Role(str, enum.Enum):
    cliente = "cliente"
    repartidor = "repartidor"
    admin = "admin"
    empleado = "empleado"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.cliente, index=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---------- Schemas ----------
class UserCreate(Strict):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    phone: Phone | None = None
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.lower()

    @field_validator("full_name")
    @classmethod
    def valid_name(cls, v: str) -> str:
        if not re.search(r"[^\W\d_]", v):
            raise ValueError("El nombre debe contener letras")
        return v

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("La contraseña debe incluir letras y números")
        return v


class UserOut(ORM):
    id: int
    email: EmailStr
    full_name: str
    phone: str | None
    role: Role
    is_active: bool
    created_at: datetime


class UserPublic(ORM):
    id: int
    full_name: str
    phone: str | None


class TokenOut(ORM):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ActiveIn(Strict):
    is_active: bool


class PasswordResetRequest(Strict):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.lower()


class PasswordResetConfirm(Strict):
    token: str = Field(min_length=32, max_length=255)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("La contraseña debe incluir letras y números")
        return v


class MessageOut(Strict):
    message: str
