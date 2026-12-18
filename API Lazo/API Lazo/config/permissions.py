"""Control de acceso por rol."""
from fastapi import Depends, HTTPException, status

from config.security_Dependencia import get_current_user
from models.usuario import Role, User


def require_roles(*roles: Role):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No tienes permiso para esta acción")
        return user

    return checker


solo_admin = require_roles(Role.admin)
admin_o_empleado = require_roles(Role.admin, Role.empleado)
solo_cliente = require_roles(Role.cliente)
solo_repartidor = require_roles(Role.repartidor)
