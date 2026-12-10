import httpx
from fastapi import HTTPException


def upstream(
    client: httpx.Client,
    method: str,
    path: str,
    *,
    ok: int = 200,
    expected_errors: tuple[int, ...] = (),
    **kwargs,
) -> httpx.Response:
    try:
        response = client.request(method, path, **kwargs)
    except httpx.RequestError as error:
        raise HTTPException(503, "Servicio dependiente temporalmente no disponible") from error
    if response.status_code == ok or response.status_code in expected_errors:
        return response
    if response.status_code == 429 or response.status_code >= 500:
        raise HTTPException(503, "Servicio dependiente temporalmente no disponible")
    raise HTTPException(502, "Respuesta inesperada del servicio dependiente")
