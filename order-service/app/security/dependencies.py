from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.deps import Users
from app.clients.user_service import get_identity
from app.core.errors import unauthorized
from app.schemas.auth import Identity
from app.security import roles


bearer = HTTPBearer(auto_error=False)


def token(credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]) -> str:
    if credentials is None:
        raise unauthorized()
    return credentials.credentials


Token = Annotated[str, Depends(token)]


def identity_relay_headers(request: Request) -> dict[str, str]:
    integration_headers = request.app.state.identity_headers
    return {**integration_headers, "X-Orders-Client-IP": request.client.host} if (
        integration_headers and request.client
    ) else {}


def identity(request: Request, users: Users, access_token: Token) -> Identity:
    return get_identity(users, access_token, identity_relay_headers(request))


Actor = Annotated[Identity, Depends(identity)]


def customer(actor: Actor) -> Identity:
    roles.require_customer(actor)
    return actor


def reviewer(actor: Actor) -> Identity:
    roles.require_reviewer(actor)
    return actor


def admin(actor: Actor) -> Identity:
    roles.require_admin(actor)
    return actor


CustomerActor = Annotated[Identity, Depends(customer)]
Reviewer = Annotated[Identity, Depends(reviewer)]
Admin = Annotated[Identity, Depends(admin)]
