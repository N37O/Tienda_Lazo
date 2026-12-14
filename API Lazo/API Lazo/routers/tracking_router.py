from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config.db import SessionLocal
from config.security_Dependencia import user_from_token
from models.pedido import Order
from models.usuario import Role
from services.tracking_service import manager, tracking_for

router = APIRouter(tags=["Seguimiento en tiempo real"])


@router.websocket("/ws/orders/{order_id}/tracking")
async def order_tracking_ws(websocket: WebSocket, order_id: int, token: str):
    """Conectar a /ws/orders/{id}/tracking?token=<JWT>. Recibe TrackingOut en JSON
    cada vez que el repartidor actualiza su ubicación o cambia el estado."""
    db = SessionLocal()
    try:
        user = user_from_token(db, token)
        order = db.get(Order, order_id)
        allowed = bool(user and order and (user.role == Role.admin or order.customer_id == user.id))
        initial = tracking_for(db, order).model_dump(mode="json") if allowed else None
    finally:
        db.close()
    if not allowed:
        await websocket.close(code=1008)  # policy violation
        return

    await manager.connect(order_id, websocket)
    await websocket.send_json(initial)
    try:
        while True:
            await websocket.receive_text()  # mantiene viva la conexión
    except WebSocketDisconnect:
        manager.disconnect(order_id, websocket)
