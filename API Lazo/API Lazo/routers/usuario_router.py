from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from config.security_Dependencia import get_current_user
from config.session_Dependencia import get_db
from models.usuario import (
    MessageOut, PasswordResetConfirm, PasswordResetRequest, TokenOut, User, UserCreate, UserOut,
)
from services import usuario_service
from services import password_reset_service

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post("/register", response_model=UserOut, status_code=201, summary="Registro de clientes")
def register(data: UserCreate, db: Session = Depends(get_db)):
    return usuario_service.register_customer(db, data)


@router.post("/login", response_model=TokenOut, summary="Inicio de sesión (username = correo)")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    return usuario_service.login(db, form.username, form.password)


@router.post("/password-reset/request", response_model=MessageOut, status_code=202,
             summary="Solicitar un enlace para restablecer la contraseña")
def request_password_reset(data: PasswordResetRequest, db: Session = Depends(get_db)):
    return password_reset_service.request_password_reset(db, data.email)


@router.post("/password-reset/confirm", status_code=204, summary="Cambiar contraseña con un enlace válido")
def confirm_password_reset(data: PasswordResetConfirm, db: Session = Depends(get_db)):
    password_reset_service.confirm_password_reset(db, data.token, data.new_password)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
