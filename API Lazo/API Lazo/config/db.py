import re
from datetime import datetime, timezone

from sqlalchemy import create_engine, inspect, text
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


def ensure_employee_role() -> None:
    """Adds the employee value to the existing MySQL users.role enum."""
    if DB_URL.get_backend_name() != "mysql":
        return
    columns = inspect(engine).get_columns("users")
    role_column = next((column for column in columns if column["name"] == "role"), None)
    if role_column is None or "empleado" in getattr(role_column["type"], "enums", []):
        return
    with engine.begin() as conn:
        conn.execute(text(
            "ALTER TABLE users MODIFY COLUMN role "
            "ENUM('cliente', 'repartidor', 'admin', 'empleado') NOT NULL DEFAULT 'cliente'"
        ))


def ensure_order_delivery_columns() -> None:
    """Adds delivery scheduling columns to databases created before that feature."""
    columns = {column["name"] for column in inspect(engine).get_columns("orders")}
    with engine.begin() as conn:
        if "requested_delivery_date" not in columns:
            conn.execute(text("ALTER TABLE orders ADD COLUMN requested_delivery_date DATE NULL"))
        if "delivery_fee" not in columns:
            conn.execute(text(
                "ALTER TABLE orders ADD COLUMN delivery_fee DECIMAL(10, 2) NOT NULL DEFAULT 0.00"
            ))


def ensure_category_parent_column() -> None:
    """Adds the self-reference used to organize categories and subcategories."""
    inspector = inspect(engine)
    columns = {column["name"] for column in inspector.get_columns("categories")}
    if "parent_id" not in columns:
        if _is_sqlite:
            with engine.begin() as conn:
                conn.execute(text(
                    "ALTER TABLE categories ADD COLUMN parent_id INTEGER NULL "
                    "REFERENCES categories (id) ON DELETE RESTRICT"
                ))
        elif DB_URL.get_backend_name() == "mysql":
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE categories ADD COLUMN parent_id INT NULL"))
        else:
            raise RuntimeError("La migración de categorías solo admite MySQL o SQLite")

    indexes = {index["name"] for index in inspect(engine).get_indexes("categories")}
    if "ix_categories_parent_id" not in indexes:
        with engine.begin() as conn:
            if _is_sqlite:
                conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS ix_categories_parent_id ON categories (parent_id)"
                ))
            else:
                conn.execute(text(
                    "CREATE INDEX ix_categories_parent_id ON categories (parent_id)"
                ))

    if DB_URL.get_backend_name() == "mysql":
        foreign_keys = {
            key["name"] for key in inspect(engine).get_foreign_keys("categories")
        }
        if "fk_categories_parent" not in foreign_keys:
            with engine.begin() as conn:
                conn.execute(text(
                    "ALTER TABLE categories ADD CONSTRAINT fk_categories_parent "
                    "FOREIGN KEY (parent_id) REFERENCES categories (id) ON DELETE RESTRICT"
                ))
