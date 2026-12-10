"""Check published Swagger documents and protected routes without changing data."""

import json
import os
import ssl
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen


def get(url, expected_status, *, tls=None):
    try:
        response = urlopen(url, timeout=10, context=tls)
    except HTTPError as error:
        response = error
    with response:
        if response.status != expected_status:
            raise AssertionError(f"{url}: HTTP {response.status}; se esperaba {expected_status}")
        return response.read()


def verify_service(name, origin, schema_path, protected_path, *, tls=None):
    docs = get(f"{origin}/docs", 200, tls=tls)
    if b"swagger" not in docs.lower():
        raise AssertionError(f"{name}: /docs no contiene Swagger")
    schema = json.loads(get(origin + schema_path, 200, tls=tls))
    if protected_path not in schema["paths"]:
        raise AssertionError(f"{name}: el contrato no incluye {protected_path}")
    get(origin + protected_path, 401, tls=tls)
    print(f"{name}: Swagger y OpenAPI disponibles, la ruta protegida exige un JWT.")


def main():
    root = Path(__file__).resolve().parents[2]
    tls = ssl.create_default_context(cafile=root / ".tls" / "ca.crt")
    users_port = int(os.getenv("USERS_HTTPS_PORT", "3001"))
    products_port = int(os.getenv("PRODUCTS_HTTPS_PORT", "8000"))
    orders_port = int(os.getenv("ORDERS_HTTP_PORT", "8001"))

    verify_service("Usuarios", f"https://127.0.0.1:{users_port}", "/docs-json", "/api/v1/auth/me", tls=tls)
    verify_service("Productos", f"https://127.0.0.1:{products_port}", "/openapi.json", "/api/v1/products/", tls=tls)
    verify_service("Órdenes", f"http://127.0.0.1:{orders_port}", "/openapi.json", "/api/v1/session")


if __name__ == "__main__":
    main()
