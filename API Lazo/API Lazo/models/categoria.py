from pydantic import Field
from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from config.db import Base
from lib.tipos import ORM, Strict


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", name="fk_categories_parent", ondelete="RESTRICT"),
        nullable=True, index=True,
    )


class CategoryIn(Strict):
    name: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=255)
    parent_id: int | None = Field(default=None, gt=0)


class CategoryOut(ORM):
    id: int
    name: str
    description: str | None
    parent_id: int | None
