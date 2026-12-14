from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config.permissions import solo_admin
from config.session_Dependencia import get_db
from models.jornada import CourierShift
from models.pedido import AdminStatusIn, AssignIn, Order, OrderOut, OrderStatus
from models.producto import Product
from models.reporte import InventoryItem
from models.ubicacion import CourierLocation, CourierLocationOut
from models.usuario import ActiveIn, Role, User, UserCreate, UserOut
from services import pedido_service, usuario_service

router = APIRouter(prefix="/admin", tags=["Administración"], dependencies=[Depends(solo_admin)])


# ---------- Pedidos ----------
@router.get("/orders", response_model=list[OrderOut])
def list_orders(
    status: OrderStatus | None = None,
    courier_id: int | None = Query(default=None, gt=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Order)
    if status:
        stmt = stmt.where(Order.status == status)
    if courier_id:
        stmt = stmt.where(Order.courier_id == courier_id)
    return db.scalars(stmt.order_by(Order.created_at.desc()).offset(skip).limit(limit)).all()


@router.post("/orders/{order_id}/status", response_model=OrderOut, summary="Confirmar / preparar / cancelar")
def change_status(order_id: int, data: AdminStatusIn, db: Session = Depends(get_db)):
    return pedido_service.admin_change_status(db, order_id, data.status)


@router.post("/orders/{order_id}/assign", response_model=OrderOut, summary="Asignar pedido a repartidor")
def assign(order_id: int, data: AssignIn, db: Session = Depends(get_db)):
    return pedido_service.assign_courier(db, order_id, data.courier_id)


# ---------- Repartidores ----------
@router.post("/couriers", response_model=UserOut, status_code=201)
def create_courier(data: UserCreate, db: Session = Depends(get_db)):
    return usuario_service.create_courier(db, data)


@router.get("/couriers", response_model=list[UserOut])
def list_couriers(db: Session = Depends(get_db)):
    return db.scalars(select(User).where(User.role == Role.repartidor).order_by(User.full_name)).all()


@router.get("/couriers/locations", response_model=list[CourierLocationOut],
            summary="Monitoreo en tiempo real (repartidores con jornada activa)")
def courier_locations(db: Session = Depends(get_db)):
    rows = db.execute(
        select(CourierLocation, User)
        .join(User, User.id == CourierLocation.courier_id)
        .join(CourierShift, CourierShift.courier_id == User.id)
        .where(CourierShift.ended_at.is_(None))
    ).all()
    out = []
    for loc, user in rows:
        active = db.scalar(
            select(func.count(Order.id)).where(Order.courier_id == user.id, Order.status == OrderStatus.en_camino)
        )
        out.append(CourierLocationOut(
            courier_id=user.id, courier_name=user.full_name, latitude=loc.latitude,
            longitude=loc.longitude, updated_at=loc.updated_at, active_orders=active or 0,
        ))
    return out


# ---------- Clientes ----------
@router.get("/customers", response_model=list[UserOut])
def list_customers(
    q: str | None = Query(default=None, min_length=1, max_length=100),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(User).where(User.role == Role.cliente)
    if q:
        term = q.strip()
        stmt = stmt.where(User.full_name.icontains(term, autoescape=True) | User.email.icontains(term, autoescape=True))
    return db.scalars(stmt.order_by(User.created_at.desc()).offset(skip).limit(limit)).all()


@router.patch("/users/{user_id}/active", response_model=UserOut, summary="Activar/desactivar cliente o repartidor")
def set_active(user_id: int, data: ActiveIn, db: Session = Depends(get_db)):
    return usuario_service.set_active(db, user_id, data.is_active)


# ---------- Inventario ----------
@router.get("/inventory", response_model=list[InventoryItem])
def inventory(
    low_stock_threshold: int | None = Query(default=None, ge=0, description="Solo productos con stock <= valor"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(Product)
    if low_stock_threshold is not None:
        stmt = stmt.where(Product.stock <= low_stock_threshold)
    return db.scalars(stmt.order_by(Product.stock, Product.name).offset(skip).limit(limit)).all()
