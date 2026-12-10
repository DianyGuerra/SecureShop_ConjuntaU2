from fastapi import HTTPException

from app.schemas.auth import Identity

ROLE_ADMIN = "ADMIN"
ROLE_CLIENT = "CLIENTE"
ROLE_REVIEWER = "RECAUDADOR"


def require_customer(actor: Identity) -> None:
    if ROLE_CLIENT not in actor.roles or {ROLE_ADMIN, ROLE_REVIEWER}.intersection(actor.roles):
        raise HTTPException(403, "Se requiere una cuenta de cliente")


def require_reviewer(actor: Identity) -> None:
    if ROLE_REVIEWER not in actor.roles or ROLE_ADMIN in actor.roles:
        raise HTTPException(403, "Se requiere una cuenta de recaudador")


def require_admin(actor: Identity) -> None:
    if ROLE_ADMIN not in actor.roles:
        raise HTTPException(403, "Se requiere una cuenta de administrador")
