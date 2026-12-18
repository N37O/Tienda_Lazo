from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config.db import (
    Base, engine, ensure_category_parent_column, ensure_database, ensure_employee_role,
    ensure_order_delivery_columns,
)
from config.settings import settings

# Importar los modelos registra las tablas en Base.metadata
from models import carrito, categoria, jornada, notificacion, password_reset, pedido, producto, ruta, ubicacion, usuario  # noqa: F401
from routers import (
    admin_router, carrito_router, categoria_router, notificacion_router, pedido_router,
    producto_router, reporte_router, repartidor_router, tracking_router, usuario_router,
)
from services.usuario_service import seed_admin


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_database()
    Base.metadata.create_all(engine)  # en producción: usar Alembic
    ensure_employee_role()
    ensure_order_delivery_columns()
    ensure_category_parent_column()
    seed_admin()
    yield


app = FastAPI(
    title="Súper Tienda Lazo – API de pedidos en línea",
    version="1.0.0",
    description="Pedidos, rutas de entrega, inventario y reportes.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials="*" not in settings.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (usuario_router, categoria_router, producto_router, carrito_router, pedido_router,
          notificacion_router, repartidor_router, admin_router, reporte_router, tracking_router):
    app.include_router(r.router)


@app.get("/health", tags=["Sistema"])
def health():
    return {"status": "ok"}
