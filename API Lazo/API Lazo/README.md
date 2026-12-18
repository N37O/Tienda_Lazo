# Súper Tienda Lazo – API de pedidos en línea

API REST + WebSocket en **Python / FastAPI** (SQLAlchemy 2, **MySQL**, Pydantic v2, JWT).
Perfiles: **cliente**, **repartidor**, **empleado** (operativo) y **administrador**.

## Estructura
```
assets/                       recursos (coloca aquí logo.png)
config/
  db.py                       conexión, Base, utcnow()
  settings.py                 variables de entorno (.env)
  security.py                 crear/leer tokens JWT
  security_Dependencia.py     usuario autenticado (Bearer)
  session_Dependencia.py      sesión de base de datos
  permissions.py              solo_admin / admin_o_empleado / solo_cliente / solo_repartidor
lib/
  pwd.py                      hash y verificación de contraseñas
  tipos.py                    tipos Pydantic compartidos (Money, Latitude…)
models/                       tabla + validaciones (schemas) por entidad
  usuario, categoria, producto, carrito, pedido,
  jornada, ubicacion, notificacion, reporte, password_reset
routers/                      un *_router.py por módulo
services/                     lógica de negocio
  usuario, password_reset, pedido, repartidor, tracking, notificacion, reporte
.env  main.py  requirements.txt
```
`../../wed/` contiene el frontend independiente.

## Base de datos (MySQL con XAMPP)
1. Abre el panel de XAMPP e inicia **MySQL** (Start).
2. Revisa el `.env` (por defecto `root` sin contraseña, `127.0.0.1:3306`).
3. Al arrancar la API se crea sola la base **`tienda_lazo`** y todas sus tablas; puedes verlas en phpMyAdmin (http://localhost/phpmyadmin).
4. Opcionalmente, importa [`database.sql`](./database.sql) desde phpMyAdmin o la consola de MySQL para crear las tablas manualmente. El script debe ejecutarse antes de iniciar la API.

## Ejecutar
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```
Docs interactivas: http://localhost:8000/docs · Admin inicial: ver `.env`.
Pruebas: `pytest -v` (usan una base SQLite temporal, no tocan `tienda_lazo`)

## Sitio web (carpeta `wed`)
El frontend está separado del backend y consume la API en `http://127.0.0.1:8000`.

1. En `.env`, permite el origen del frontend en `CORS_ORIGINS` (el valor por defecto ya incluye `http://127.0.0.1:5500`) y reinicia la API.
2. Inicia FastAPI desde `API Lazo/API Lazo`:
   ```powershell
   python -m uvicorn main:app --reload
   ```
3. En otra terminal, sirve la carpeta independiente `wed`:
   ```powershell
   cd "C:\Users\rivas\Downloads\tienda_lazos\wed"
   python -m http.server 5500 --bind 127.0.0.1
   ```
4. Abre http://127.0.0.1:5500. La documentación de la API sigue disponible en http://127.0.0.1:8000/docs.

La tienda incluye vistas para clientes, repartidores y administración. El mapa de ubicación de repartidores es solo para operaciones y requiere conexión a internet; los clientes no pueden ver la ubicación en vivo.

## Horarios de pedidos
La tienda recibe pedidos de lunes a viernes de **8:00 a 17:00** y los sábados de **8:00 a 12:00**. Los domingos permanece cerrada. La API rechaza pedidos fuera de esos horarios. Los pedidos recibidos antes de la salida de las **8:30** pueden entregarse el mismo día; después se programan para el siguiente día de entrega, con **$2.00 USD** de envío. Si el siguiente día es domingo, se usa el lunes.

## Categorías
El catálogo admite categorías principales y subcategorías de un nivel. Los productos se pueden asignar a cualquiera de ellas; al filtrar una categoría principal se incluyen sus subcategorías.

## Recuperación de contraseña
El login incluye **¿Olvidaste tu contraseña?**. La API envía un enlace de un solo uso que vence después de `PASSWORD_RESET_MINUTES` (30 minutos por defecto). Para activar el envío, configura en `.env` `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` y `SMTP_FROM`; para Gmail utiliza una contraseña de aplicación, no la contraseña normal de la cuenta. Configura `FRONTEND_URL` con la dirección donde se sirve `wed` y reinicia FastAPI. No compartas ni guardes credenciales SMTP en el código.

## Endpoints
| Módulo | Rutas |
|---|---|
| Auth | `POST /auth/register`, `POST /auth/login`, `POST /auth/password-reset/request`, `POST /auth/password-reset/confirm`, `GET /auth/me` |
| Catálogo | `GET /categories`, `GET /products?q=&category_id=`, CRUD admin |
| Carrito | `/cart`, `/cart/items` |
| Pedidos | `POST /orders`, `GET /orders`, `GET /orders/{id}`, `POST /orders/{id}/cancel` |
| Ubicación operativa | `GET /orders/{id}/tracking` y WS `/ws/orders/{id}/tracking?token=JWT` (solo administración y empleados) |
| Notificaciones | `GET /notifications`, `POST /notifications/{id}/read` |
| Repartidor | `/courier/shift/start|end`, `/courier/location`, `/courier/orders`, `…/start|deliver` |
| Admin | `/admin/orders`, `…/status`, `…/assign`, `/admin/routes`, `/admin/couriers`, `/admin/couriers/locations`, `/admin/employees`, `/admin/customers`, `/admin/inventory` |
| Reportes | `GET /admin/reports/sales`, `GET /admin/reports/deliveries` |

Flujo: `pendiente → confirmado → preparando → en_camino → entregado` (o `cancelado`, que devuelve stock).

## Rutas de entrega
El administrador gestiona rutas desde **Panel de control → Rutas**. Cada ruta tiene un día semanal (no se permiten domingos) y uno o varios repartidores. Al asignar un pedido, el administrador selecciona una ruta y un repartidor que pertenezca a ella. La API solo permite iniciar la entrega en el día configurado (hora de El Salvador, UTC−6) y conserva la ruta en el pedido; una ruta vinculada a pedidos no se puede eliminar.

La API crea las tablas de rutas al iniciar. Si se crea la base manualmente, `database.sql` incluye `delivery_routes`, `delivery_route_couriers` y `order_delivery_routes`.

## Cuentas de empleados
El administrador crea una cuenta individual por persona desde **Panel de control → Empleados**. Los empleados pueden gestionar pedidos y rutas y consultar repartidores y ubicaciones; no pueden administrar cuentas, clientes, inventario, catálogo ni reportes. Al iniciar, la API actualiza automáticamente el `ENUM` de MySQL existente para admitir el rol `empleado`.
