"""Check published Swagger documents and protected routes without changing data."""

import json
import os
import ssl
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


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
    tls = ssl.create_default_context(cafile=os.getenv("GATEWAY_CA_FILE", root / ".tls" / "ca.crt"))
    origin = os.getenv("GATEWAY_TEST_URL", f"https://127.0.0.1:{os.getenv('GATEWAY_PORT', '8088')}")
    verify_service("Usuarios", origin, "/docs-json", "/api/v1/auth/me", tls=tls)
    verify_service("Productos", origin, "/docs/products/openapi.json", "/api/v1/products/", tls=tls)
    verify_service("Órdenes", origin, "/docs/orders/openapi.json", "/api/v1/session", tls=tls)
    get(origin + "/internal/orders/catalog", 404, tls=tls)
    get(origin + "/api/v1/inexistente", 404, tls=tls)
    get(origin + "/api/v1/health", 200, tls=tls)
    get(origin + "/api/v1/health/products", 200, tls=tls)
    get(origin + "/api/v1/products", 401, tls=tls)
    get(origin + "/health", 200, tls=tls)
    get(origin + "/", 200, tls=tls)
    init = get(origin + "/docs/swagger-ui-init.js", 200, tls=tls)
    for path in (b"/docs/products/openapi.json", b"/docs/orders/openapi.json"):
        assert path in init, "El selector Swagger debe incluir las tres APIs"
    oversized = Request(origin + "/api/v1/session", data=b" " * 20000,
                        headers={"Content-Type": "application/json"}, method="POST")
    get(oversized, 413, tls=tls)
    print("Gateway: rutas internas bloqueadas y salud de las tres APIs disponible.")
    print("Gateway: selector Swagger, redirección y límite de cuerpo verificados.")


if __name__ == "__main__":
    main()
