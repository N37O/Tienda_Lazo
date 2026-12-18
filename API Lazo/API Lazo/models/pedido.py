import enum
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import Date, DateTime, Enum, Double, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base, utcnow
from lib.tipos import ORM, Latitude, Longitude, Money, Strict
from models.ruta import DeliveryRoute, DeliveryRouteSummary, order_delivery_routes
from models.usuario import User, UserPublic


class OrderStatus(str, enum.Enum):
    pendiente = "pendiente"
    confirmado = "confirmado"
    preparando = "preparando"
    en_camino = "en_camino"
    entregado = "entregado"
    cancelado = "cancelado"


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    courier_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    status: Mapped[OrderStatus] = mapped_column(Enum(OrderStatus), default=OrderStatus.pendiente, index=True)
    delivery_address: Mapped[str] = mapped_column(String(255))
    delivery_latitude: Mapped[float] = mapped_column(Double)
    delivery_longitude: Mapped[float] = mapped_column(Double)
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    requested_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    delivery_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), server_default=text("0.00"))
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    customer: Mapped[User] = relationship(foreign_keys=[customer_id])
    courier: Mapped[User | None] = relationship(foreign_keys=[courier_id])
    delivery_route: Mapped[DeliveryRoute | None] = relationship(
        secondary=order_delivery_routes, back_populates="orders", uselist=False
    )
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    product_name: Mapped[str] = mapped_column(String(150))  # copia del nombre al comprar
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # copia del precio al comprar
    quantity: Mapped[int] = mapped_column(Integer)
    order: Mapped[Order] = relationship(back_populates="items")

    @property
    def subtotal(self) -> Decimal:
        return self.unit_price * self.quantity


class CheckoutIn(Strict):
    delivery_address: str = Field(min_length=5, max_length=255)
    delivery_latitude: Latitude
    delivery_longitude: Longitude
    notes: str | None = Field(default=None, max_length=300)
    requested_delivery_date: date | None = None
    expected_delivery_fee: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)


class DeliveryOptionsOut(Strict):
    today: date
    next_delivery_date: date
    orders_open: bool
    today_available: bool
    today_delivery_fee: Money
    next_delivery_fee: Money


class OrderItemOut(ORM):
    product_id: int
    product_name: str
    unit_price: Money
    quantity: int
    subtotal: Money


class OrderOut(ORM):
    id: int
    status: OrderStatus
    total: Money
    delivery_fee: Money
    requested_delivery_date: date | None
    delivery_address: str
    delivery_latitude: float
    delivery_longitude: float
    notes: str | None
    created_at: datetime
    assigned_at: datetime | None
    started_at: datetime | None
    delivered_at: datetime | None
    customer: UserPublic
    courier: UserPublic | None
    delivery_route: DeliveryRouteSummary | None = None
    items: list[OrderItemOut]


class AdminStatusIn(Strict):
    status: Literal["confirmado", "preparando", "cancelado"]


class AssignIn(Strict):
    courier_id: int = Field(gt=0)
    route_id: int = Field(gt=0)


class TrackingOut(BaseModel):
    order_id: int
    status: OrderStatus
    courier_name: str | None = None
    courier_latitude: float | None = None
    courier_longitude: float | None = None
    location_updated_at: datetime | None = None
    distance_km: float | None = None
    eta_minutes: int | None = None
