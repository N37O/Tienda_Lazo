from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from config.permissions import admin_o_empleado, solo_cliente
from config.security_Dependencia import get_current_user
from config.session_Dependencia import get_db
from models.pedido import CheckoutIn, DeliveryOptionsOut, Order, OrderOut, OrderStatus, TrackingOut
from models.usuario import User
from services import pedido_service
from services.tracking_service import tracking_for

router = APIRouter(prefix="/orders", tags=["Pedidos (cliente)"])


@router.post("", response_model=OrderOut, status_code=201, summary="Crear pedido desde el carrito")
def checkout(data: CheckoutIn, user: User = Depends(solo_cliente), db: Session = Depends(get_db)):
    return pedido_service.checkout(db, user, data)


@router.get("/delivery-options", response_model=DeliveryOptionsOut, summary="Fechas y costo de entrega disponibles")
def delivery_options(user: User = Depends(solo_cliente), db: Session = Depends(get_db)):
    return pedido_service.delivery_options(db)


@router.get("", response_model=list[OrderOut], summary="Historial de pedidos")
def my_orders(
    status: OrderStatus | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(solo_cliente),
    db: Session = Depends(get_db),
):
    stmt = select(Order).where(Order.customer_id == user.id)
    if status:
        stmt = stmt.where(Order.status == status)
    return db.scalars(stmt.order_by(Order.created_at.desc()).offset(skip).limit(limit)).all()


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return pedido_service.get_visible_order(db, order_id, user)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: int, user: User = Depends(solo_cliente), db: Session = Depends(get_db)):
    return pedido_service.customer_cancel(db, order_id, user)


@router.get("/{order_id}/tracking", response_model=TrackingOut, summary="Ubicación operativa del repartidor")
def tracking(order_id: int, _: User = Depends(admin_o_empleado), db: Session = Depends(get_db)):
    return tracking_for(db, pedido_service.get_order_or_404(db, order_id))
