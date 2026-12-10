from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response

from app.api.deps import Users
from app.clients import user_service
from app.schemas.auth import Login, NewUser
from app.security.dependencies import Actor, Admin, Token, identity_relay_headers

router = APIRouter(tags=["Cuentas y sesiones"])


@router.post("/session")
def login(payload: Login, users: Users, request: Request):
    content = user_service.login(users, payload, identity_relay_headers(request))
    return Response(content, media_type="application/json", headers={"Cache-Control": "no-store"})


@router.get("/session")
def session(actor: Actor):
    return actor


@router.delete("/session", status_code=204)
def logout(users: Users, access_token: Token):
    user_service.logout(users, access_token)
    return Response(status_code=204)


@router.post("/admin/users", status_code=201)
def create_user(payload: NewUser, users: Users, actor: Admin, access_token: Token):
    user_id = user_service.create_user(users, access_token, payload)
    return {"id": user_id, "username": payload.username}


@router.put("/admin/users/{user_id}/customer-role", status_code=204)
def assign_customer(user_id: UUID, users: Users, actor: Admin, access_token: Token):
    if user_id == actor.userId:
        raise HTTPException(403, "La cuenta ADMIN no puede asignarse CLIENTE")
    user_service.assign_customer(users, access_token, user_id)
    return Response(status_code=204)
