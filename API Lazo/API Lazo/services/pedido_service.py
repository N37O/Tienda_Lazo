from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from models.carrito import CartItem
from models.jornada import CourierShift
from models.pedido import CheckoutIn, Order, OrderItem, OrderStatus
from models.producto import Product
from models.ruta import DeliveryRoute, is_courier_assigned
from models.usuario import Role, User
from services.notificacion_service import notify, notify_admins
from config.db import utcnow

ADMIN_TRANSITIONS = {
    OrderStatus.pendiente: {OrderStatus.confirmado, OrderStatus.cancelado},
    OrderStatus.confirmado: {OrderStatus.preparando, OrderStatus.cancelado},
    OrderStatus.preparando: {OrderStatus.cancelado},
}


def get_order_or_404(db: Session, order_id: int) -> Order:
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(404, "Pedido no encontrado")
    return order


def get_visible_order(db: Session, order_id: int, user: User) -> Order:
    """Cliente: solo los suyos. Admin: todos."""
    order = get_order_or_404(db, order_id)
    if order.customer_id != user.id and user.role != Role.admin:
        raise HTTPException(404, "Pedido no encontrado")  # no revelar existencia
    return order


def get_open_shift(db: Session, courier_id: int) -> CourierShift | None:
    return db.scalar(
        select(CourierShift).where(CourierShift.courier_id == courier_id, CourierShift.ended_at.is_(None))
    )


def cancel_order(db: Session, order: Order, reason: str) -> None:
    """Cancela y devuelve el stock reservado."""
    for item in order.items:
        product = db.get(Product, item.product_id)
        if product:
            product.stock += item.quantity
    order.status = OrderStatus.cancelado
    notify(db, order.customer_id, f"Tu pedido #{order.id} fue cancelado. {reason}", order.id)
    if order.courier_id:
        notify(db, order.courier_id, f"El pedido #{order.id} fue cancelado.", order.id)


def checkout(db: Session, user: User, data: CheckoutIn) -> Order:
    cart = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    if not cart:
        raise HTTPException(400, "El carrito está vacío")

    order = Order(customer_id=user.id, **data.model_dump())
    total, problems = Decimal("0"), []
    for ci in cart:
        product = db.scalar(select(Product).where(Product.id == ci.product_id).with_for_update())
        if not product or not product.is_active:
            problems.append(f"Un producto del carrito ya no está disponible (id {ci.product_id})")
            continue
        if product.stock < ci.quantity:
            problems.append(f"Stock insuficiente de '{product.name}' (disponible: {product.stock})")
            continue
        product.stock -= ci.quantity
        order.items.append(OrderItem(
            product_id=product.id, product_name=product.name,
            unit_price=product.price, quantity=ci.quantity,
        ))
        total += product.price * ci.quantity
    if problems:
        db.rollback()
        raise HTTPException(409, detail=problems)

    order.total = total
    db.add(order)
    db.flush()
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    notify(db, user.id, f"Recibimos tu pedido #{order.id}. Te avisaremos cuando sea confirmado.", order.id)
    notify_admins(db, f"Nuevo pedido #{order.id} por ${total}", order.id)
    db.commit()
    return order


def customer_cancel(db: Session, order_id: int, user: User) -> Order:
    order = get_visible_order(db, order_id, user)
    if order.status not in (OrderStatus.pendiente, OrderStatus.confirmado):
        raise HTTPException(409, f"No se puede cancelar un pedido en estado '{order.status.value}'")
    cancel_order(db, order, "Cancelado por el cliente.")
    notify_admins(db, f"El cliente canceló el pedido #{order.id}", order.id)
    db.commit()
    return order


def admin_change_status(db: Session, order_id: int, status: str) -> Order:
    order = get_order_or_404(db, order_id)
    new = OrderStatus(status)
    if new not in ADMIN_TRANSITIONS.get(order.status, set()):
        raise HTTPException(409, f"Transición no permitida: {order.status.value} → {new.value}")
    if new == OrderStatus.cancelado:
        cancel_order(db, order, "Cancelado por la tienda.")
    else:
        order.status = new
        msg = {"confirmado": "fue confirmado", "preparando": "está siendo preparado"}[new.value]
        notify(db, order.customer_id, f"Tu pedido #{order.id} {msg}.", order.id)
    db.commit()
    return order


def assign_courier(db: Session, order_id: int, courier_id: int, route_id: int) -> Order:
    order = get_order_or_404(db, order_id)
    if order.status not in (OrderStatus.confirmado, OrderStatus.preparando):
        raise HTTPException(409, "Solo se asignan pedidos 'confirmado' o 'preparando'")
    route = db.get(DeliveryRoute, route_id)
    if not route:
        raise HTTPException(404, "Ruta no encontrada")
    courier = db.get(User, courier_id)
    if not courier or courier.role != Role.repartidor or not courier.is_active:
        raise HTTPException(404, "Repartidor no encontrado o inactivo")
    if not is_courier_assigned(route, courier.id):
        raise HTTPException(409, "El repartidor no está asignado a esta ruta")
    if not get_open_shift(db, courier.id):
        raise HTTPException(409, "El repartidor no tiene jornada iniciada")
    order.courier_id = courier.id
    order.delivery_route = route
    order.assigned_at = utcnow()
    notify(db, courier.id, f"Se te asignó el pedido #{order.id}: {order.delivery_address}", order.id)
    notify(db, order.customer_id, f"Tu pedido #{order.id} fue asignado a {courier.full_name}.", order.id)
    db.commit()
    return order
