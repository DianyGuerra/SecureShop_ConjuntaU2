"""Exercise the unified stack. Run only against a disposable demonstration database."""

import json
import os
import ssl
from pathlib import Path
from decimal import Decimal
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


BASE = os.getenv("ORDERS_TEST_URL", f"https://127.0.0.1:{os.getenv('GATEWAY_PORT', '8088')}")
TLS = ssl.create_default_context(
    cafile=os.getenv("VERIFY_CA_FILE") or Path(__file__).resolve().parents[2] / ".tls" / "ca.crt"
)
prefix = uuid4().hex[:9]


def call(method, path, status, token=None, payload=None, request_id=None):
    headers = {"Accept": "application/json"}
    if request_id:
        headers["X-Request-Id"] = request_id
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        headers["Content-Type"] = "application/json"
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(BASE + ("/api/v1" if path != "/health" else "") + path,
                      method=method, data=data, headers=headers)
    try:
        response = urlopen(request, timeout=12, context=TLS)
    except HTTPError as error:
        response = error
    with response:
        body = response.read()
        if response.status != status:
            raise AssertionError(f"{method} {path}: HTTP {response.status}, expected {status}")
        if request_id and response.headers.get("X-Request-Id") != request_id:
            raise AssertionError("El identificador de solicitud no coincide en la respuesta")
        return json.loads(body) if body else None


def login(username, password):
    return call("POST", "/session", 200, payload={"identifier": username, "password": password})["accessToken"]


def order_count():
    import psycopg

    with psycopg.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        connect_timeout=5,
    ) as connection:
        return connection.execute("SELECT count(*) FROM orders").fetchone()[0]


def register(admin, suffix):
    username = f"test-{prefix}-{suffix}"
    password = f"Demo{uuid4().hex}!"
    digits = str(uuid4().int)[-9:]
    user = call("POST", "/admin/users", 201, admin, {
        "cedula": "1" + digits, "nombres": "Cliente Prueba", "apellidos": "SecureShop",
        "fechaNacimiento": "1998-04-01", "username": username, "email": f"{username}@example.test",
        "telefono": "0" + digits, "password": password,
    })
    assert set(user) == {"id", "username"}
    assert user["username"] == username
    call("PUT", f"/admin/users/{user['id']}/customer-role", 204, admin)
    return login(username, password)


def main():
    if os.getenv("VERIFY_DISPOSABLE_STACK") != "1":
        raise SystemExit("Usa VERIFY_DISPOSABLE_STACK=1 solo con una base de demostración desechable.")
    call("GET", "/health", 200)
    with urlopen(f"{BASE}/docs", timeout=10, context=TLS) as docs:
        assert docs.status == 200 and b"Swagger UI" in docs.read()
    with urlopen(f"{BASE}/openapi.json", timeout=10, context=TLS) as schema:
        paths = json.load(schema)["paths"]
        assert "post" in paths["/api/v1/session"]
        assert "post" in paths["/api/v1/admin/users"]
        assert "put" in paths["/api/v1/admin/users/{user_id}/customer-role"]
        assert "post" in paths["/api/v1/orders"]
        assert "post" in paths["/api/v1/orders/{order_id}/approve"]
    admin = login("shop-admin", os.environ["BOOTSTRAP_ADMIN_PASSWORD"])
    reviewer = login("shop-recaudador", os.environ["BOOTSTRAP_REVIEWER_PASSWORD"])
    admin_id = call("GET", "/session", 200, admin)["userId"]
    call("PUT", f"/admin/users/{admin_id}/customer-role", 403, admin)
    buyer, stranger = register(admin, "buyer"), register(admin, "stranger")
    product = next(product for product in call("GET", "/catalog", 200, buyer) if product["stock"] >= 2)
    product_id = product["productId"]
    line = {"productId": product_id, "quantity": 1}
    payload = {"items": [line]}
    call("POST", "/orders", 401, payload=payload)
    call("POST", "/orders", 403, admin, payload)
    call("POST", "/orders", 403, reviewer, payload)
    call("POST", "/orders", 409, buyer, payload)
    call("PUT", "/customers/me", 200, buyer, {"name": "Cliente Prueba", "address": "Quito"})
    call("POST", "/orders", 422, buyer, {"items": [{**line, "price": 0}]})
    call("POST", "/orders", 422, buyer, {"items": [{**line, "quantity": 0}]})
    call("POST", "/orders", 422, buyer, {"items": [line, line]})
    before_invalid_product = call("GET", "/orders?limit=100", 200, buyer)
    before_count = order_count() if os.getenv("VERIFY_DB_STATE") == "1" else None
    call("POST", "/orders", 409, buyer, {"items": [{**line, "productId": str(uuid4())}]})
    after_invalid_product = call("GET", "/orders?limit=100", 200, buyer)
    assert after_invalid_product == before_invalid_product
    if before_count is not None:
        assert order_count() == before_count
        print("Producto inexistente: 409 y conteo de PostgreSQL sin cambios.")
    call("POST", "/orders", 409, buyer, {"items": [{**line, "quantity": product['stock'] + 1}]})
    request_id = f"verify-create-{uuid4().hex}"
    order = call("POST", "/orders", 201, buyer, payload, request_id=request_id)
    order_path = f"/orders/{order['id']}"
    created_events = call("GET", f"{order_path}/events", 200, buyer)
    assert created_events[0]["action"] == "CREATED"
    assert created_events[0]["request_id"] == request_id
    assert Decimal(order["total"]) == Decimal(product["unitPrice"])
    assert order["company_name"] and order["customer_name"] == "Cliente Prueba"
    call("GET", order_path, 404, stranger)
    call("POST", f"{order_path}/approve", 403, buyer)
    assert call("POST", f"{order_path}/approve", 200, reviewer)["status"] == "APPROVED"
    assert call("POST", f"{order_path}/approve", 200, reviewer)["status"] == "APPROVED"
    call("POST", f"{order_path}/reject", 409, reviewer, {"reason": "Ya fue aprobada"})
    assert [e["action"] for e in call("GET", f"{order_path}/events", 200, buyer)] == [
        "CREATED", "APPROVAL_STARTED", "APPROVED",
    ]
    rejected = call("POST", "/orders", 201, buyer, payload)
    path = f"/orders/{rejected['id']}/reject"
    assert call("POST", path, 200, reviewer, {"reason": "Prueba de rechazo"})["status"] == "REJECTED"
    updated = next(item for item in call("GET", "/catalog", 200, buyer) if item["productId"] == product_id)
    assert updated["stock"] == product["stock"] - 1
    call("DELETE", "/session", 204, buyer)
    call("POST", "/orders", 401, buyer, payload)
    print("Flujo aprobado: alta sin credenciales, autoasignación denegada, validaciones, acceso, correlación, auditoría, stock, rechazo y revocación.")


if __name__ == "__main__":
    main()
