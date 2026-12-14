from datetime import datetime

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from config.db import Base, utcnow
from lib.tipos import ORM


class CourierShift(Base):
    __tablename__ = "courier_shifts"
    id: Mapped[int] = mapped_column(primary_key=True)
    courier_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ShiftOut(ORM):
    id: int
    courier_id: int
    started_at: datetime
    ended_at: datetime | None
