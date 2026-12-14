from pydantic import BaseModel, Field
from sqlalchemy import CheckConstraint, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base
from lib.tipos import Money, Strict
from models.producto import Product, ProductOut


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_cart_user_product"),
        CheckConstraint("quantity > 0", name="ck_cart_qty"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    product: Mapped[Product] = relationship()


class CartAddIn(Strict):
    product_id: int = Field(gt=0)
    quantity: int = Field(default=1, ge=1, le=100)


class CartQtyIn(Strict):
    quantity: int = Field(ge=1, le=100)


class CartItemOut(BaseModel):
    product: ProductOut
    quantity: int
    subtotal: Money


class CartOut(BaseModel):
    items: list[CartItemOut]
    total: Money
