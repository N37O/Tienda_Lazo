from sqlalchemy import select
from sqlalchemy.orm import Session

from models.notificacion import Notification
from models.usuario import Role, User


def notify(db: Session, user_id: int, message: str, order_id: int | None = None) -> None:
    db.add(Notification(user_id=user_id, order_id=order_id, message=message))


def notify_admins(db: Session, message: str, order_id: int | None = None) -> None:
    for admin_id in db.scalars(select(User.id).where(User.role == Role.admin, User.is_active)):
        notify(db, admin_id, message, order_id)
