from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import DateTime, Double, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from config.db import Base, utcnow
from lib.tipos import Latitude, Longitude, Strict


class CourierLocation(Base):
    """Última ubicación conocida de cada repartidor."""
    __tablename__ = "courier_locations"
    courier_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    latitude: Mapped[float] = mapped_column(Double)
    longitude: Mapped[float] = mapped_column(Double)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class LocationIn(Strict):
    latitude: Latitude
    longitude: Longitude


class CourierLocationOut(BaseModel):
    courier_id: int
    courier_name: str
    latitude: float
    longitude: float
    updated_at: datetime
    active_orders: int
