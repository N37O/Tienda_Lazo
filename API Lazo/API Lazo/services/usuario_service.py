from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from config.db import SessionLocal
from config.security import create_access_token
from config.settings import settings
from lib.pwd import hash_password, verify_password
from models.usuario import Role, TokenOut, User, UserCreate, UserOut


def _create(db: Session, data: UserCreate, role: Role) -> User:
    if db.scalar(select(User).where(User.email == data.email)):
        raise HTTPException(409, "Ya existe una cuenta con ese correo")
    user = User(
        email=data.email, full_name=data.full_name, phone=data.phone,
        hashed_password=hash_password(data.password), role=role,
    )
    db.add(user)
    db.commit()
    return user


def register_customer(db: Session, data: UserCreate) -> User:
    return _create(db, data, Role.cliente)


def create_courier(db: Session, data: UserCreate) -> User:
    return _create(db, data, Role.repartidor)


def create_employee(db: Session, data: UserCreate) -> User:
    return _create(db, data, Role.empleado)


def login(db: Session, email: str, password: str) -> TokenOut:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(401, "Correo o contraseña incorrectos")
    if not user.is_active:
        raise HTTPException(403, "Cuenta desactivada. Contacta a la tienda")
    return TokenOut(access_token=create_access_token(user.id, user.role.value), user=UserOut.model_validate(user))


def set_active(db: Session, user_id: int, is_active: bool) -> User:
    user = db.get(User, user_id)
    if not user or user.role == Role.admin:
        raise HTTPException(404, "Usuario no encontrado")
    user.is_active = is_active
    db.commit()
    return user


def seed_admin() -> None:
    """Crea el administrador inicial si no existe ninguno."""
    with SessionLocal() as db:
        if not db.scalar(select(User).where(User.role == Role.admin).limit(1)):
            db.add(User(
                email=settings.ADMIN_EMAIL.lower(), full_name="Administrador Lazo",
                hashed_password=hash_password(settings.ADMIN_PASSWORD), role=Role.admin,
            ))
            db.commit()
