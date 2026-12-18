from decimal import Decimal
from typing import Annotated

from pydantic import Field, field_validator
from sqlalchemy import CheckConstraint, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from config.db import Base
from lib.tipos import ORM, Money, Strict


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("stock >= 0", name="ck_product_stock"),
        CheckConstraint("price > 0", name="ck_product_price"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    stock: Mapped[int] = mapped_column(Integer, default=0)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)


_Price = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]


class ProductIn(Strict):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    price: _Price
    stock: int = Field(default=0, ge=0, le=1_000_000)
    image_url: str | None = Field(default=None, max_length=500, pattern=r"^https?://\S+$")
    category_id: int = Field(gt=0)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("El nombre debe tener al menos 2 caracteres")
        return value


class ProductUpdate(Strict):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    price: _Price | None = None
    image_url: str | None = Field(default=None, max_length=500, pattern=r"^https?://\S+$")
    category_id: int | None = Field(default=None, gt=0)
    is_active: bool | None = None
    stock: int | None = Field(default=None, ge=0, le=1_000_000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if len(value) < 2:
            raise ValueError("El nombre debe tener al menos 2 caracteres")
        return value


class StockIn(Strict):
    stock: int = Field(ge=0, le=1_000_000)


class ProductOut(ORM):
    id: int
    name: str
    description: str | None
    price: Money
    stock: int
    image_url: str | None
    is_active: bool
    category_id: int
