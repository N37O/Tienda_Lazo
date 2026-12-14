from pydantic import Field
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from config.db import Base
from lib.tipos import ORM, Strict


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CategoryIn(Strict):
    name: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=255)


class CategoryOut(ORM):
    id: int
    name: str
    description: str | None
