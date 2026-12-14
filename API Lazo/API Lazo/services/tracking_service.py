"""Geolocalización: distancia, ETA, seguimiento y difusión por WebSocket."""
import math
from collections import defaultdict

from anyio import from_thread
from fastapi import WebSocket
from sqlalchemy.orm import Session

from config.settings import settings
from models.pedido import Order, OrderStatus, TrackingOut
from models.ubicacion import CourierLocation


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def eta_minutes(distance_km: float) -> int:
    """ETA aproximado: distancia en línea recta x1.3 (factor de calles) / velocidad media."""
    return max(1, math.ceil(distance_km * 1.3 / settings.AVG_SPEED_KMH * 60))


def tracking_for(db: Session, order: Order) -> TrackingOut:
    out = TrackingOut(order_id=order.id, status=order.status)
    if order.courier_id and order.status in (OrderStatus.preparando, OrderStatus.en_camino):
        out.courier_name = order.courier.full_name
        loc = db.get(CourierLocation, order.courier_id)
        if loc:
            dist = haversine_km(loc.latitude, loc.longitude, order.delivery_latitude, order.delivery_longitude)
            out.courier_latitude = loc.latitude
            out.courier_longitude = loc.longitude
            out.location_updated_at = loc.updated_at
            out.distance_km = round(dist, 2)
            out.eta_minutes = eta_minutes(dist) if order.status == OrderStatus.en_camino else None
    return out


class ConnectionManager:
    """Clientes suscritos al seguimiento de un pedido (en memoria, 1 proceso)."""

    def __init__(self) -> None:
        self.rooms: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, order_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self.rooms[order_id].add(ws)

    def disconnect(self, order_id: int, ws: WebSocket) -> None:
        self.rooms[order_id].discard(ws)
        if not self.rooms[order_id]:
            self.rooms.pop(order_id, None)

    async def broadcast(self, order_id: int, payload: dict) -> None:
        for ws in list(self.rooms.get(order_id, ())):
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(order_id, ws)


manager = ConnectionManager()


def broadcast_from_sync(order_id: int, payload: dict) -> None:
    """Permite emitir desde endpoints síncronos (corren en threadpool)."""
    try:
        from_thread.run(manager.broadcast, order_id, payload)
    except RuntimeError:
        pass  # sin event loop: el REST de tracking sigue funcionando
