import os
import tempfile

_db = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db}"
os.environ["ADMIN_EMAIL"] = "admin@test.com"
os.environ["ADMIN_PASSWORD"] = "Admin12345"

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client, email, password):
    r = client.post("/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_full_flow(client):
    admin = login(client, "admin@test.com", "Admin12345")

    # catálogo
    cat = client.post("/categories", json={"name": "Lácteos"}, headers=admin).json()
    prod = client.post("/products", headers=admin, json={
        "name": "Leche 1L", "price": "1.25", "stock": 10, "category_id": cat["id"]}).json()
    assert prod["price"] == 1.25

    # registro y validaciones
    bad = client.post("/auth/register", json={"email": "x@x.com", "full_name": "Ana", "password": "corta"})
    assert bad.status_code == 422
    weak = client.post("/auth/register", json={"email": "x@x.com", "full_name": "Ana", "password": "solosletras"})
    assert weak.status_code == 422
    ok = {"email": "Ana@Test.com", "full_name": "Ana Pérez", "phone": "71234567", "password": "Clave1234"}
    assert client.post("/auth/register", json=ok).status_code == 201
    assert client.post("/auth/register", json=ok).status_code == 409
    cli = login(client, "ana@test.com", "Clave1234")

    # el cliente no puede administrar
    assert client.post("/categories", json={"name": "X1"}, headers=cli).status_code == 403
    assert client.get("/admin/orders").status_code == 401

    # carrito: stock
    assert client.post("/cart/items", json={"product_id": prod["id"], "quantity": 11}, headers=cli).status_code == 409
    assert client.post("/cart/items", json={"product_id": prod["id"], "quantity": 0}, headers=cli).status_code == 422
    cart = client.post("/cart/items", json={"product_id": prod["id"], "quantity": 4}, headers=cli).json()
    assert cart["total"] == 5.0

    # checkout con coordenadas inválidas
    addr = {"delivery_address": "Col. Escalón, calle 1", "delivery_latitude": 13.70, "delivery_longitude": -89.23}
    assert client.post("/orders", json={**addr, "delivery_latitude": 123}, headers=cli).status_code == 422
    order = client.post("/orders", json=addr, headers=cli)
    assert order.status_code == 201, order.text
    oid = order.json()["id"]
    assert order.json()["total"] == 5.0
    assert client.get("/cart", headers=cli).json()["items"] == []
    assert client.get(f"/products/{prod['id']}").json()["stock"] == 6  # stock descontado

    # cancelar devuelve stock
    client.post("/cart/items", json={"product_id": prod["id"], "quantity": 1}, headers=cli)
    o2 = client.post("/orders", json=addr, headers=cli).json()["id"]
    assert client.post(f"/orders/{o2}/cancel", headers=cli).status_code == 200
    assert client.get(f"/products/{prod['id']}").json()["stock"] == 6

    # repartidor
    c = {"email": "rep@test.com", "full_name": "Luis Repartidor", "phone": "+50370001111", "password": "Reparto123"}
    courier = client.post("/admin/couriers", json=c, headers=admin).json()
    rep = login(client, "rep@test.com", "Reparto123")

    # flujo admin
    assert client.post(f"/admin/orders/{oid}/status", json={"status": "preparando"}, headers=admin).status_code == 409
    assert client.post(f"/admin/orders/{oid}/status", json={"status": "confirmado"}, headers=admin).status_code == 200
    assert client.post(f"/admin/orders/{oid}/assign", json={"courier_id": courier["id"]}, headers=admin).status_code == 409  # sin jornada
    assert client.post("/courier/location", json={"latitude": 13.7, "longitude": -89.2}, headers=rep).status_code == 409
    assert client.post("/courier/shift/start", headers=rep).status_code == 201
    assert client.post("/courier/shift/start", headers=rep).status_code == 409
    assert client.post(f"/admin/orders/{oid}/assign", json={"courier_id": courier["id"]}, headers=admin).status_code == 200
    client.post(f"/admin/orders/{oid}/status", json={"status": "preparando"}, headers=admin)

    assert client.post("/courier/location", json={"latitude": 91, "longitude": 0}, headers=rep).status_code == 422
    assert client.post("/courier/location", json={"latitude": 13.69, "longitude": -89.22}, headers=rep).status_code == 204
    assert client.post(f"/courier/orders/{oid}/start", headers=rep).status_code == 200

    # seguimiento del cliente
    tr = client.get(f"/orders/{oid}/tracking", headers=cli).json()
    assert tr["status"] == "en_camino" and tr["eta_minutes"] >= 1 and tr["courier_latitude"] == 13.69
    locs = client.get("/admin/couriers/locations", headers=admin).json()
    assert len(locs) == 1 and locs[0]["active_orders"] == 1

    # otro cliente no ve el pedido
    client.post("/auth/register", json={"email": "otro@test.com", "full_name": "Otro Cliente", "password": "Clave1234"})
    otro = login(client, "otro@test.com", "Clave1234")
    assert client.get(f"/orders/{oid}", headers=otro).status_code == 404

    # no cerrar jornada con pedido en camino; entregar
    assert client.post("/courier/shift/end", headers=rep).status_code == 409
    assert client.post(f"/courier/orders/{oid}/deliver", headers=rep).status_code == 200
    assert client.post(f"/courier/orders/{oid}/deliver", headers=rep).status_code == 409
    assert client.post("/courier/shift/end", headers=rep).status_code == 200

    # reportes y notificaciones
    sales = client.get("/admin/reports/sales", headers=admin).json()
    assert sales["orders"] == 1 and sales["total_sales"] == 5.0
    assert client.get("/admin/reports/sales?date_from=2030-02-01&date_to=2030-01-01", headers=admin).status_code == 422
    deliv = client.get("/admin/reports/deliveries", headers=admin).json()
    assert deliv["total_deliveries"] == 1
    assert len(client.get("/notifications", headers=cli).json()) >= 4
    assert client.get("/admin/inventory?low_stock_threshold=10", headers=admin).status_code == 200


def test_websocket_tracking(client):
    admin = login(client, "admin@test.com", "Admin12345")
    token = admin["Authorization"].split()[1]
    oid = client.get("/admin/orders?status=entregado", headers=admin).json()[0]["id"]
    with client.websocket_connect(f"/ws/orders/{oid}/tracking?token={token}") as ws:
        assert ws.receive_json()["order_id"] == oid


def test_frontend_is_separate_from_api(client):
    assert client.get("/").status_code == 404
    response = client.options("/categories", headers={
        "Origin": "http://127.0.0.1:5500",
        "Access-Control-Request-Method": "GET",
    })
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5500"


def test_password_reset_link_is_single_use(client, monkeypatch):
    from urllib.parse import parse_qs, urlparse

    from config.settings import settings
    from services import password_reset_service

    for key, value in {
        "SMTP_HOST": "smtp.example.com",
        "SMTP_PORT": 587,
        "SMTP_USERNAME": "mailer@example.com",
        "SMTP_PASSWORD": "test-secret",
        "SMTP_FROM": "mailer@example.com",
    }.items():
        monkeypatch.setattr(settings, key, value)

    sent = []
    monkeypatch.setattr(password_reset_service, "_send_reset_email", lambda recipient, link: sent.append((recipient, link)))

    unknown = client.post("/auth/password-reset/request", json={"email": "unknown@test.com"})
    known = client.post("/auth/password-reset/request", json={"email": "admin@test.com"})
    assert unknown.status_code == known.status_code == 202
    assert unknown.json() == known.json()
    assert len(sent) == 1 and sent[0][0] == "admin@test.com"

    token = parse_qs(urlparse(sent[0][1]).query)["reset_token"][0]
    invalid_password = client.post("/auth/password-reset/confirm", json={
        "token": token,
        "new_password": "weak",
    })
    assert invalid_password.status_code == 422

    reset = client.post("/auth/password-reset/confirm", json={
        "token": token,
        "new_password": "NewSecret123",
    })
    assert reset.status_code == 204
    assert client.post("/auth/password-reset/confirm", json={
        "token": token,
        "new_password": "AnotherSecret123",
    }).status_code == 400
    assert client.post("/auth/login", data={
        "username": "admin@test.com",
        "password": "Admin12345",
    }).status_code == 401
    assert client.post("/auth/login", data={
        "username": "admin@test.com",
        "password": "NewSecret123",
    }).status_code == 200
