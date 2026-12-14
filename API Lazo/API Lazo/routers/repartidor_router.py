from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from config.permissions import solo_repartidor
from config.session_Dependencia import get_db
from models.jornada import ShiftOut
from models.pedido import OrderOut
from models.ubicacion import LocationIn
from models.usuario import User
from services import repartidor_service as svc

router = APIRouter(prefix="/courier", tags=["Repartidor"])


@router.post("/shift/start", response_model=ShiftOut, status_code=201, summary="Iniciar jornada")
def start_shift(user: User = Depends(solo_repartidor), db: Session = Depends(get_db)):
    return svc.start_shift(db, user)


@router.post("/shift/end", response_model=ShiftOut, summary="Cerrar jornada")
def end_shift(user: User = Depends(solo_repartidor), db: Session = Depends(get_db)):
    return svc.end_shift(db, user)


@router.post("/location", status_code=204, summary="Actualizar ubicación (llamar cada pocos segundos)")
def update_location(data: LocationIn, user: User = Depends(solo_repartidor), db: Session = Depends(get_db)):
    svc.update_location(db, user, data)


@router.get("/orders", response_model=list[OrderOut], summary="Pedidos asignados")
def my_orders(history: bool = False, user: User = Depends(solo_repartidor), db: Session = Depends(get_db)):
    return svc.list_orders(db, user, history)


@router.post("/orders/{order_id}/start", response_model=OrderOut, summary="Salir a entregar")
def start_delivery(order_id: int, user: User = Depends(solo_repartidor), db: Session = Depends(get_db)):
    return svc.start_delivery(db, user, order_id)


@router.post("/orders/{order_id}/deliver", response_model=OrderOut, summary="Confirmar entrega")
def deliver(order_id: int, user: User = Depends(solo_repartidor), db: Session = Depends(get_db)):
    return svc.deliver(db, user, order_id)
