"""Dependencia que obtiene el usuario autenticado a partir del token Bearer."""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from config.security import decode_token
from config.session_Dependencia import get_db
from models.usuario import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def user_from_token(db: Session, token: str) -> User | None:
    payload = decode_token(token)
    if not payload:
        return None
    try:
        user = db.get(User, int(payload["sub"]))
    except (KeyError, ValueError):
        return None
    return user if user and user.is_active else None


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    user = user_from_token(db, token)
    if not user:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Credenciales inválidas o sesión expirada",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
