from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header

from app.api.deps import Config, DB, Limit, Offset, Products
from app.schemas.order import EventRead, OrderInput, OrderRead, Reject, ReviewerOrderRead
from app.security.dependencies import Actor, CustomerActor, Reviewer
from app.security.roles import ROLE_REVIEWER
from app.services import order_service

router = APIRouter(prefix="/orders")


@router.post(
    "", status_code=201, response_model=OrderRead,
    responses={409: {"description": "Conflicto de perfil, stock o clave de idempotencia"}},
)
def create_order(
    payload: OrderInput, products: Products, config: Config, actor: CustomerActor, db: DB,
    idempotency_key: Annotated[
        UUID | None,
        Header(description="UUID opcional. Repetir la clave y las líneas devuelve la orden del mismo comprador."),
    ] = None,
):
    return order_service.create_order(db, products, config, actor, payload, idempotency_key)


@router.get("", response_model=list[OrderRead | ReviewerOrderRead])
def list_orders(actor: Actor, db: DB, offset: Offset = 0, limit: Limit = 25):
    schema = ReviewerOrderRead if ROLE_REVIEWER in actor.roles else OrderRead
    return [schema.model_validate(order) for order in order_service.list_orders(db, actor, offset, limit)]


@router.get("/{order_id}", response_model=OrderRead | ReviewerOrderRead)
def get_order(order_id: UUID, actor: Actor, db: DB):
    schema = ReviewerOrderRead if ROLE_REVIEWER in actor.roles else OrderRead
    return schema.model_validate(order_service.get_order(db, actor, order_id))


@router.get("/{order_id}/events", response_model=list[EventRead])
def get_events(order_id: UUID, actor: Actor, db: DB):
    return order_service.get_events(db, actor, order_id)


@router.post("/{order_id}/approve", response_model=ReviewerOrderRead)
def approve(order_id: UUID, products: Products, actor: Reviewer, db: DB):
    return order_service.approve(db, products, actor, order_id)


@router.post("/{order_id}/reject", response_model=ReviewerOrderRead)
def reject(order_id: UUID, payload: Reject, actor: Reviewer, db: DB):
    return order_service.reject(db, actor, order_id, payload.reason)
