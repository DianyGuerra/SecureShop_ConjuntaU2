"""Create two reproducible demo orders through the running Orders API."""

import json
import ssl
from os import environ
from uuid import UUID

import httpx

from app.core.order_ids import order_id_for_key


BUYER = {
    "cedula": "1000000901",
    "nombres": "Cliente",
    "apellidos": "Demo Órdenes",
    "fechaNacimiento": "1998-04-01",
    "username": "secure-shop-demo-orders",
    "email": "secure-shop-demo-orders@example.test",
    "telefono": "0997000901",
}
PROFILE = {"name": "Cliente Demo Órdenes", "address": "Quito, dirección de demostración"}
DEMO_ORDERS = {
    "aprobar": UUID("594cf421-3162-4b65-9730-324186fc8f1e"),
    "rechazar": UUID("5aaf2336-ea2a-46ad-be19-b21e3ca9ec35"),
}


def request(client, method, path, expected, **kwargs):
    response = client.request(method, path, **kwargs)
    if response.status_code not in expected:
        raise RuntimeError(f"{method} {path}: HTTP {response.status_code}")
    return response


def login(client, identifier, password, *expected):
    return request(client, "POST", "session", expected, json={"identifier": identifier, "password": password})


def bearer(response):
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


def admin_session(client):
    password = environ.get("BOOTSTRAP_ADMIN_PASSWORD")
    if not password:
        raise RuntimeError("Configura BOOTSTRAP_ADMIN_PASSWORD para preparar el comprador de demostración.")
    return bearer(login(client, "shop-admin", password, 200))


def verify_demo_identity(identity):
    if identity["username"] != BUYER["username"] or identity["email"] != BUYER["email"]:
        raise RuntimeError("La cuenta autenticada no corresponde al comprador de demostración.")
    if set(identity["roles"]) - {"CLIENTE"}:
        raise RuntimeError("El comprador de demostración tiene roles distintos de CLIENTE.")


def demo_buyer(client, password):
    admin = None
    session = login(client, BUYER["username"], password, 200, 401)
    if session.status_code == 401:
        admin = admin_session(client)
        request(client, "POST", "admin/users", (201, 409), headers=admin,
                json={**BUYER, "password": password})
        session = login(client, BUYER["username"], password, 200)

    headers = bearer(session)
    identity = request(client, "GET", "session", (200,), headers=headers).json()
    verify_demo_identity(identity)
    if "CLIENTE" not in identity["roles"]:
        admin = admin or admin_session(client)
        request(client, "PUT", f"admin/users/{identity['userId']}/customer-role", (204, 409), headers=admin)
        identity = request(client, "GET", "session", (200,), headers=headers).json()
        verify_demo_identity(identity)
        if "CLIENTE" not in identity["roles"]:
            raise RuntimeError("No se pudo confirmar el rol CLIENTE del comprador de demostración.")
    return UUID(identity["userId"]), headers


def in_stock_product(client, headers, required_stock):
    offset = 0
    while True:
        products = request(client, "GET", "catalog", (200,), headers=headers,
                           params={"offset": offset, "limit": 100}).json()
        for product in products:
            if product["stock"] >= required_stock:
                return product["productId"]
        if len(products) < 100:
            raise RuntimeError("El catálogo no tiene un producto activo con stock suficiente para la demo.")
        offset += len(products)


def seed_demo_orders(client, password):
    buyer_id, headers = demo_buyer(client, password)
    result = {}
    missing = {}
    for label, key in DEMO_ORDERS.items():
        path = f"orders/{order_id_for_key(buyer_id, key)}"
        response = request(client, "GET", path, (200, 404), headers=headers)
        if response.status_code == 200:
            result[label] = response.json()
        else:
            missing[label] = (key, path)

    if missing:
        product_id = in_stock_product(client, headers, len(missing))
        request(client, "PUT", "customers/me", (200,), headers=headers, json=PROFILE)
        for label, (key, path) in missing.items():
            response = request(
                client, "POST", "orders", (201, 409),
                headers={**headers, "Idempotency-Key": str(key)},
                json={"items": [{"productId": product_id, "quantity": 1}]},
            )
            if response.status_code == 409:
                # Another invocation may have chosen a different product and won the insert.
                existing = request(client, "GET", path, (200, 404), headers=headers)
                if existing.status_code == 404:
                    raise RuntimeError(f"No se pudo preparar la orden para {label}: HTTP 409")
                response = existing
            result[label] = response.json()

    return {
        label: {field: result[label][field] for field in ("id", "status", "total")}
        for label in DEMO_ORDERS
    }


def main():
    if environ.get("SEED_DEMO_ORDERS") != "1":
        raise SystemExit("Usa SEED_DEMO_ORDERS=1 únicamente en el entorno de demostración.")
    password = environ.get("ORDERS_SEED_BUYER_PASSWORD", "")
    if not 12 <= len(password) <= 128:
        raise SystemExit("Configura ORDERS_SEED_BUYER_PASSWORD con 12 a 128 caracteres.")
    if password == environ.get("BOOTSTRAP_ADMIN_PASSWORD"):
        raise SystemExit("Usa una contraseña distinta para el comprador de demostración.")

    try:
        tls = ssl.create_default_context(cafile=environ.get("UPSTREAM_CA_FILE", "/run/secrets/internal_ca"))
        with httpx.Client(
            base_url="https://127.0.0.1:8001/api/v1/", timeout=10, verify=tls,
            trust_env=False, follow_redirects=False,
        ) as client:
            print(json.dumps(seed_demo_orders(client, password), indent=2))
    except (OSError, RuntimeError, httpx.HTTPError) as error:
        raise SystemExit(f"No se pudo ejecutar la seed de Órdenes: {error}") from None


if __name__ == "__main__":
    main()
