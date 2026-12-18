from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from models.pedido import Order, OrderStatus
from models.ruta import DeliveryRoute, DeliveryRouteIn
from models.usuario import Role, User


def _couriers_for_route(db: Session, courier_ids: list[int]) -> list[User]:
    if not courier_ids:
        return []
    couriers = db.scalars(
        select(User).where(
            User.id.in_(courier_ids),
            User.role == Role.repartidor,
            User.is_active.is_(True),
        )
    ).all()
    if len(couriers) != len(courier_ids):
        raise HTTPException(422, "Todos los repartidores deben existir y estar activos")
    return list(couriers)


def list_routes(db: Session) -> list[DeliveryRoute]:
    return db.scalars(
        select(DeliveryRoute)
        .options(selectinload(DeliveryRoute.couriers))
        .order_by(DeliveryRoute.name)
    ).all()


def get_route(db: Session, route_id: int) -> DeliveryRoute:
    route = db.scalar(
        select(DeliveryRoute)
        .options(selectinload(DeliveryRoute.couriers))
        .where(DeliveryRoute.id == route_id)
    )
    if not route:
        raise HTTPException(404, "Ruta no encontrada")
    return route


def _check_unique_name(db: Session, name: str, route_id: int | None = None) -> None:
    stmt = select(DeliveryRoute.id).where(DeliveryRoute.name.ilike(name))
    if route_id is not None:
        stmt = stmt.where(DeliveryRoute.id != route_id)
    if db.scalar(stmt):
        raise HTTPException(409, "Ya existe una ruta con ese nombre")


def create_route(db: Session, data: DeliveryRouteIn) -> DeliveryRoute:
    _check_unique_name(db, data.name)
    route = DeliveryRoute(
        name=data.name,
        delivery_day=data.delivery_day,
        couriers=_couriers_for_route(db, data.courier_ids),
    )
    db.add(route)
    db.commit()
    return get_route(db, route.id)


def update_route(db: Session, route_id: int, data: DeliveryRouteIn) -> DeliveryRoute:
    route = get_route(db, route_id)
    _check_unique_name(db, data.name, route_id)
    couriers = _couriers_for_route(db, data.courier_ids)
    removed_ids = {courier.id for courier in route.couriers} - {courier.id for courier in couriers}
    if removed_ids and db.scalar(
        select(Order.id)
        .where(
            Order.delivery_route.has(DeliveryRoute.id == route_id),
            Order.courier_id.in_(removed_ids),
            Order.status == OrderStatus.en_camino,
        )
        .limit(1)
    ):
        raise HTTPException(409, "No se puede quitar un repartidor con entregas en camino")
    route.name = data.name
    route.delivery_day = data.delivery_day
    route.couriers = couriers
    db.commit()
    return get_route(db, route_id)


def delete_route(db: Session, route_id: int) -> None:
    route = get_route(db, route_id)
    if db.scalar(
        select(Order.id)
        .where(Order.delivery_route.has(DeliveryRoute.id == route_id))
        .limit(1)
    ):
        raise HTTPException(409, "No se puede eliminar una ruta vinculada a pedidos")
    db.delete(route)
    db.commit()
