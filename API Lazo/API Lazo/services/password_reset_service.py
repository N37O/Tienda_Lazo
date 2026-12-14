import hashlib
import logging
import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import urlencode

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from config.db import utcnow
from config.settings import settings
from lib.pwd import hash_password
from models.password_reset import PasswordResetToken
from models.usuario import User

logger = logging.getLogger(__name__)
GENERIC_RESPONSE = {
    "message": "Si el correo está asociado a una cuenta, recibirás un enlace para restablecer tu contraseña."
}


def _validate_mail_settings() -> None:
    required = (
        settings.SMTP_HOST,
        settings.SMTP_USERNAME,
        settings.SMTP_PASSWORD,
        settings.SMTP_FROM,
    )
    if not all(required):
        raise HTTPException(
            status_code=503,
            detail="La recuperación por correo no está configurada. Contacta al administrador.",
        )
    if settings.PASSWORD_RESET_MINUTES < 1:
        raise RuntimeError("PASSWORD_RESET_MINUTES debe ser mayor que cero")


def _send_reset_email(recipient: str, link: str) -> None:
    message = EmailMessage()
    message["Subject"] = "Restablece tu contraseña de Súper Tienda Lazo"
    message["From"] = settings.SMTP_FROM
    message["To"] = recipient
    message.set_content(
        "Recibimos una solicitud para restablecer la contraseña de tu cuenta de Súper Tienda Lazo.\n\n"
        f"Abre este enlace para elegir una contraseña nueva (vence en {settings.PASSWORD_RESET_MINUTES} minutos):\n"
        f"{link}\n\n"
        "Si no solicitaste este cambio, puedes ignorar este mensaje."
    )

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as client:
        client.ehlo()
        if settings.SMTP_USE_TLS:
            client.starttls(context=ssl.create_default_context())
            client.ehlo()
        client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        client.send_message(message)


def request_password_reset(db: Session, email: str) -> dict[str, str]:
    _validate_mail_settings()
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not user:
        return GENERIC_RESPONSE

    now = utcnow()
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    reset = PasswordResetToken(
        user_id=user.id,
        token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_MINUTES),
    )
    db.add(reset)
    db.commit()
    link = f"{settings.FRONTEND_URL}/?{urlencode({'reset_token': raw_token})}"

    try:
        _send_reset_email(user.email, link)
    except (OSError, smtplib.SMTPException, ValueError):
        reset.used_at = utcnow()
        db.commit()
        logger.exception("No se pudo enviar un correo de restablecimiento de contraseña")
    return GENERIC_RESPONSE


def confirm_password_reset(db: Session, raw_token: str, new_password: str) -> None:
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    reset = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash)
        .with_for_update()
    )
    now = utcnow()
    if not reset or reset.used_at is not None or reset.expires_at <= now:
        raise HTTPException(status_code=400, detail="El enlace expiró o ya fue utilizado. Solicita uno nuevo.")

    user = db.get(User, reset.user_id)
    if not user:
        raise HTTPException(status_code=400, detail="El enlace expiró o ya fue utilizado. Solicita uno nuevo.")

    user.hashed_password = hash_password(new_password)
    reset.used_at = now
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.id != reset.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.commit()
