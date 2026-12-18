from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from config.db import utcnow
from config.settings import settings
from models.jornada import CourierShift
from models.pedido import Order, OrderStatus
from models.ruta import DeliveryDay, current_delivery_date, current_delivery_day, is_courier_assigned
from models.ubicacion import CourierLocation, LocationIn
from models.usuario import User
from services.notificacion_service import notify
from services.pedido_service import get_open_shift, get_order_or_404
from services.tracking_service import broadcast_from_sync, haversine_km, tracking_for


def _my_order(db: Session, order_id: int, courier: User) -> Order:
    order = get_order_or_404(db, order_id)
    if order.courier_id != courier.id:
        raise HTTPException(404, "Pedido no encontrado")
    return order


def start_shift(db: Session, courier: User) -> CourierShift:
    if get_open_shift(db, courier.id):
        raise HTTPException(409, "Ya tienes una jornada iniciada")
    shift = CourierShift(courier_id=courier.id)
    db.add(shift)
    db.commit()
    return shift


def end_shift(db: Session, courier: User) -> CourierShift:
    shift = get_open_shift(db, courier.id)
    if not shift:
        raise HTTPException(409, "No tienes una jornada iniciada")
    pending = db.scalar(
        select(Order.id).where(Order.courier_id == courier.id, Order.status == OrderStatus.en_camino).limit(1)
    )
    if pending:
        raise HTTPException(409, "Tienes pedidos en camino; confirma su entrega antes de cerrar la jornada")
    shift.ended_at = utcnow()
    db.commit()
    return shift


def update_location(db: Session, courier: User, data: LocationIn) -> None:
    if not get_open_shift(db, courier.id):
        raise HTTPException(409, "Debes iniciar tu jornada para compartir ubicación")
    loc = db.get(CourierLocation, courier.id)
    if loc:
        loc.latitude, loc.longitude, loc.updated_at = data.latitude, data.longitude, utcnow()
    else:
        db.add(CourierLocation(courier_id=courier.id, latitude=data.latitude, longitude=data.longitude))
    db.commit()
    active = db.scalars(
        select(Order).where(Order.courier_id == courier.id, Order.status == OrderStatus.en_camino)
    ).all()
    for order in active:
        broadcast_from_sync(order.id, tracking_for(db, order).model_dump(mode="json"))


def list_orders(db: Session, courier: User, history: bool) -> list[Order]:
    states = (
        [OrderStatus.entregado, OrderStatus.cancelado]
        if history
        else [OrderStatus.confirmado, OrderStatus.preparando, OrderStatus.en_camino]
    )
    stmt = select(Order).where(Order.courier_id == courier.id, Order.status.in_(states))
    return db.scalars(stmt.order_by(Order.assigned_at.desc()).limit(100)).all()


def start_delivery(db: Session, courier: User, order_id: int) -> Order:
    order = _my_order(db, order_id, courier)
    route = order.delivery_route
    if not route or not is_courier_assigned(route, courier.id):
        raise HTTPException(403, "No tienes autorización para realizar entregas en esta ruta")
    if current_delivery_day() == DeliveryDay.domingo:
        raise HTTPException(409, "No se realizan entregas los domingos")
    if route.delivery_day != current_delivery_day():
        raise HTTPException(409, f"Esta ruta se entrega los {route.delivery_day.value}")
    if order.requested_delivery_date and order.requested_delivery_date != current_delivery_date():
        raise HTTPException(409, "La fecha solicitada para este pedido no es hoy")
    if not get_open_shift(db, courier.id):
        raise HTTPException(409, "Debes iniciar tu jornada")
    if not db.get(CourierLocation, courier.id):
        raise HTTPException(409, "Envía tu ubicación antes de salir a entregar")
    if order.status != OrderStatus.preparando:
        raise HTTPException(409, f"El pedido está en estado '{order.status.value}'; debe estar 'preparando'")
    order.status = OrderStatus.en_camino
    order.started_at = utcnow()
    notify(db, order.customer_id, f"Tu pedido #{order.id} va en camino. Te avisaremos cuando sea entregado.", order.id)
    db.commit()
    broadcast_from_sync(order.id, tracking_for(db, order).model_dump(mode="json"))
    return order


def deliver(db: Session, courier: User, order_id: int) -> Order:
    order = _my_order(db, order_id, courier)
    if not order.delivery_route or not is_courier_assigned(order.delivery_route, courier.id):
        raise HTTPException(403, "No tienes autorización para realizar entregas en esta ruta")
    if order.status != OrderStatus.en_camino:
        raise HTTPException(409, "Solo se puede entregar un pedido que está 'en_camino'")
    if settings.MAX_DELIVERY_DISTANCE_M > 0:
        loc = db.get(CourierLocation, courier.id)
        dist_m = haversine_km(loc.latitude, loc.longitude, order.delivery_latitude, order.delivery_longitude) * 1000
        if dist_m > settings.MAX_DELIVERY_DISTANCE_M:
            raise HTTPException(409, f"Estás a {dist_m:.0f} m del destino; acércate para confirmar la entrega")
    order.status = OrderStatus.entregado
    order.delivered_at = utcnow()
    notify(db, order.customer_id, f"Tu pedido #{order.id} fue entregado. ¡Gracias por comprar en Súper Tienda Lazo!", order.id)
    db.commit()
    broadcast_from_sync(order.id, tracking_for(db, order).model_dump(mode="json"))
    return order
