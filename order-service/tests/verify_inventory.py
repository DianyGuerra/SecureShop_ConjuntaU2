"""Run inside Products on a disposable Compose stack to exercise real locking."""

import json
import os
import ssl
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


def call(tls, method, path, expected, payload=None, *, authorized=True):
    headers = {"Content-Type": "application/json"}
    if authorized:
        headers["X-Order-Service-Key"] = os.environ["ORDER_SERVICE_KEY"]
    request = Request(f"https://products:8000/internal/orders/{path}", method=method,
                      headers=headers, data=json.dumps(payload).encode() if payload else None)
    try:
        response = urlopen(request, timeout=10, context=tls)
    except HTTPError as error:
        response = error
    with response:
        assert response.status == expected, (method, response.status, expected)
        return json.load(response) if response.status == 200 else None


if __name__ == "__main__":
    if os.getenv("VERIFY_DISPOSABLE_STACK") != "1":
        raise SystemExit("Usa VERIFY_DISPOSABLE_STACK=1 solo con un catálogo desechable.")
    tls = ssl.create_default_context(cafile="/run/secrets/internal_ca")
    call(tls, "GET", "catalog", 403, authorized=False)
    product = next(item for item in call(tls, "GET", "catalog", 200) if item["stock"] >= 3)
    path = f"{uuid4()}/allocation"
    items = {"items": [{"productId": product["productId"], "quantity": 2}]}
    with ThreadPoolExecutor(2) as executor:
        results = [executor.submit(call, tls, "PUT", path, 204, items) for _ in range(2)]
        for result in results:
            result.result()
    call(tls, "PUT", path, 409, {"items": [{"productId": product["productId"], "quantity": 1}]})
    updated = next(item for item in call(tls, "GET", "catalog", 200) if item["productId"] == product["productId"])
    assert updated["stock"] == product["stock"] - 2
    print("Inventario verificado: control interno, descuento concurrente único y conflicto de detalle.")
