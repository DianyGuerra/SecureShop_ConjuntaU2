from uuid import UUID

import httpx
from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError

from app.clients.http import upstream
from app.schemas.order import OrderInput
from app.schemas.product import ProductQuote

catalog_adapter = TypeAdapter(list[ProductQuote])


def read_catalog(response: httpx.Response) -> list[ProductQuote]:
    try:
        return catalog_adapter.validate_json(response.content)
    except ValidationError as error:
        raise HTTPException(502, "Respuesta inválida de Productos") from error


def list_catalog(client: httpx.Client, offset: int, limit: int) -> list[ProductQuote]:
    response = upstream(client, "GET", "/internal/orders/catalog", params={"offset": offset, "limit": limit})
    return read_catalog(response)


def quote(client: httpx.Client, payload: OrderInput) -> list[ProductQuote]:
    response = upstream(client, "POST", "/internal/orders/quote",
                        json=payload.model_dump(mode="json"), expected_errors=(409,))
    if response.status_code == 409:
        raise HTTPException(409, "Uno de los productos no está disponible en la cantidad solicitada")
    return read_catalog(response)


def allocate_stock(client: httpx.Client, order_id: UUID, quantities: dict[UUID, int]) -> bool:
    payload = {"items": [{"productId": str(product_id), "quantity": quantity}
                         for product_id, quantity in quantities.items()]}
    result = upstream(client, "PUT", f"/internal/orders/{order_id}/allocation",
                      ok=204, expected_errors=(409,), json=payload)
    if result.status_code == 204:
        return True
    try:
        detail = result.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    if detail in ("Stock insuficiente", "Un producto no existe o no está disponible"):
        return False
    raise HTTPException(502, "Conflicto inesperado en inventario")
