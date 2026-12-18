import enum
from datetime import date, datetime, time, timedelta, timezone
from typing import TYPE_CHECKING

from pydantic import Field, field_validator
from sqlalchemy import Column, Enum, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db import Base
from lib.tipos import ORM, Strict
from models.usuario import Role, User, UserOut

if TYPE_CHECKING:
    from models.pedido import Order


class DeliveryDay(str, enum.Enum):
    lunes = "lunes"
    martes = "martes"
    miercoles = "miercoles"
    jueves = "jueves"
    viernes = "viernes"
    sabado = "sabado"
    domingo = "domingo"


EL_SALVADOR_TIMEZONE = timezone(timedelta(hours=-6))
SHOP_OPEN_TIME = time(8)
SHOP_WEEKDAY_CLOSE_TIME = time(17)
SHOP_SATURDAY_CLOSE_TIME = time(12)
COURIER_DEPARTURE_TIME = time(8, 30)


delivery_route_couriers = Table(
    "delivery_route_couriers",
    Base.metadata,
    Column("route_id", ForeignKey("delivery_routes.id", ondelete="CASCADE"), primary_key=True),
    Column("courier_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
)

order_delivery_routes = Table(
    "order_delivery_routes",
    Base.metadata,
    Column("order_id", ForeignKey("orders.id", ondelete="RESTRICT"), primary_key=True),
    Column("route_id", ForeignKey("delivery_routes.id", ondelete="RESTRICT"), nullable=False, index=True),
)


class DeliveryRoute(Base):
    __tablename__ = "delivery_routes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    delivery_day: Mapped[DeliveryDay] = mapped_column(
        Enum(DeliveryDay, values_callable=lambda days: [day.value for day in days])
    )
    couriers: Mapped[list[User]] = relationship(secondary=delivery_route_couriers)
    orders: Mapped[list["Order"]] = relationship(
        secondary=order_delivery_routes, back_populates="delivery_route"
    )


class DeliveryRouteIn(Strict):
    name: str = Field(min_length=2, max_length=80)
    delivery_day: DeliveryDay
    courier_ids: list[int] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("El nombre debe tener al menos 2 caracteres")
        return value

    @field_validator("courier_ids")
    @classmethod
    def validate_courier_ids(cls, values: list[int]) -> list[int]:
        if any(courier_id < 1 for courier_id in values):
            raise ValueError("Los repartidores deben tener un ID válido")
        if len(values) != len(set(values)):
            raise ValueError("No se puede asignar el mismo repartidor más de una vez")
        return values

    @field_validator("delivery_day")
    @classmethod
    def reject_sunday_deliveries(cls, value: DeliveryDay) -> DeliveryDay:
        if value == DeliveryDay.domingo:
            raise ValueError("No hay entregas los domingos")
        return value


class DeliveryRouteSummary(ORM):
    id: int
    name: str
    delivery_day: DeliveryDay


class DeliveryRouteOut(DeliveryRouteSummary):
    couriers: list[UserOut]


def current_delivery_datetime() -> datetime:
    return datetime.now(timezone.utc).astimezone(EL_SALVADOR_TIMEZONE)


def current_delivery_date() -> date:
    return current_delivery_datetime().date()


def current_delivery_day() -> DeliveryDay:
    return list(DeliveryDay)[current_delivery_date().weekday()]


def is_courier_assigned(route: DeliveryRoute, courier_id: int) -> bool:
    return any(
        courier.id == courier_id and courier.role == Role.repartidor and courier.is_active
        for courier in route.couriers
    )
