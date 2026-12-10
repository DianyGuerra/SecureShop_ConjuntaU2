from uuid import UUID

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

from app.clients.http import upstream
from app.core.errors import unauthorized
from app.schemas.auth import Identity, Login, NewUser


def auth_headers(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


def get_identity(client: httpx.Client, access_token: str, integration_headers: dict[str, str] | None = None) -> Identity:
    response = upstream(client, "GET", "/api/v1/auth/me",
                        headers={**(integration_headers or {}), **auth_headers(access_token)},
                        expected_errors=(401, 429))
    if response.status_code == 401:
        raise unauthorized()
    if response.status_code == 429:
        raise HTTPException(429, "Demasiadas consultas de identidad")
    try:
        return Identity.model_validate_json(response.content)
    except ValidationError as error:
        raise HTTPException(502, "Respuesta inválida de Usuarios") from error


def login(client: httpx.Client, payload: Login, integration_headers: dict[str, str]) -> bytes:
    response = upstream(client, "POST", "/api/v1/auth/login",
                        headers=integration_headers, json=payload.model_dump(), expected_errors=(401, 429))
    if response.status_code == 401:
        raise unauthorized()
    if response.status_code == 429:
        raise HTTPException(429, "Demasiados intentos de inicio de sesión")
    return response.content


def logout(client: httpx.Client, access_token: str) -> None:
    response = upstream(client, "POST", "/api/v1/auth/logout", ok=204,
                        headers=auth_headers(access_token), expected_errors=(401,))
    if response.status_code == 401:
        raise unauthorized()


def create_user(client: httpx.Client, access_token: str, payload: NewUser) -> UUID:
    response = upstream(client, "POST", "/api/v1/users", ok=201,
                        headers=auth_headers(access_token), json=payload.model_dump(),
                        expected_errors=(400, 401, 403, 409))
    if response.status_code != 201:
        raise HTTPException(response.status_code, "No se pudo registrar la cuenta en Usuarios")
    try:
        return UUID(response.json()["id"])
    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(502, "Respuesta inválida de Usuarios") from error


def find_customer_role(client: httpx.Client, headers: dict[str, str]) -> UUID:
    for page in range(1, 11):
        roles = upstream(client, "GET", "/api/v1/roles", headers=headers,
                         params={"page": page, "limit": 100})
        try:
            document = roles.json()
            for role in document["data"]:
                if role["rol"] == "CLIENTE" and role["estado"]:
                    return UUID(role["id"])
            if page >= document["meta"]["totalPages"]:
                break
        except (ValueError, KeyError, TypeError) as error:
            raise HTTPException(502, "Respuesta inválida de Usuarios") from error
    raise HTTPException(409, "El rol CLIENTE no está disponible en Usuarios")


def assign_customer(client: httpx.Client, access_token: str, user_id: UUID) -> None:
    headers = auth_headers(access_token)
    role_id = find_customer_role(client, headers)
    result = upstream(client, "POST", "/api/v1/user-roles", headers=headers, ok=201,
                      json={"userId": str(user_id), "roleId": str(role_id)},
                      expected_errors=(400, 403, 404, 409))
    if result.status_code != 201:
        raise HTTPException(result.status_code, "No se pudo asignar CLIENTE en Usuarios")
