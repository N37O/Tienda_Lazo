import re
from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from config.settings import settings


def _build_url() -> URL:
    if settings.DATABASE_URL:
        return make_url(settings.DATABASE_URL)
    return URL.create(
        "mysql+pymysql",
        username=settings.DB_USER,
        password=settings.DB_PASSWORD or None,
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        database=settings.DB_NAME,
        query={"charset": "utf8mb4"},
    )


DB_URL = _build_url()
_is_sqlite = DB_URL.get_backend_name() == "sqlite"

engine = create_engine(
    DB_URL,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=True,
    pool_recycle=3600,  # MySQL cierra conexiones inactivas
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    """UTC 'naive' (consistente entre MySQL y SQLite)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ensure_database() -> None:
    """Crea la base `tienda_lazo` en MySQL/XAMPP si todavía no existe."""
    if DB_URL.get_backend_name() != "mysql":
        return
    name = DB_URL.database or ""
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise RuntimeError("DB_NAME solo puede tener letras, números y guion bajo")
    server_engine = create_engine(DB_URL.set(database=None), pool_pre_ping=True)
    try:
        with server_engine.begin() as conn:
            conn.execute(text(
                f"CREATE DATABASE IF NOT EXISTS `{name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            ))
    except OperationalError as exc:
        raise RuntimeError(
            "No se pudo conectar a MySQL. Verifica que MySQL esté iniciado en el panel de XAMPP "
            "y que DB_HOST, DB_PORT, DB_USER y DB_PASSWORD del .env sean correctos."
        ) from exc
    finally:
        server_engine.dispose()
