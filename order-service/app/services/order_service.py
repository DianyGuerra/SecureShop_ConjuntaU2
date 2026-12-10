from decimal import Decimal
from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clients import product_service
from app.core.config import Settings
from app.core.order_ids import order_id_for_key
from app.core.time import utc_now
from app.crud import customer, order as store
from app.models.order import Order
from app.models.order_event import OrderEvent
from app.models.order_item import OrderItem
from app.schemas.auth import Identity
from app.schemas.order import OrderInput
from app.schemas.product import ProductQuote
from app.security.roles import ROLE_REVIEWER, require_customer, require_reviewer


def build_items(payload: OrderInput, quotes: list[ProductQuote]) -> list[OrderItem]:
    catalog = {product.productId: product for product in quotes}
    if len(quotes) != len(payload.items) or catalog.keys() != {line.productId for line in payload.items}:
        raise HTTPException(502, "La cotización no coincide con la orden")

    items = []
    for line in payload.items:
        product = catalog[line.productId]
        if line.quantity > product.stock:
            raise HTTPException(409, "Stock insuficiente")
        items.append(OrderItem(
            product_id=line.productId,
            name=product.name,
            sku=product.sku,
            quantity=line.quantity,
            unit_price=product.unitPrice,
            subtotal=product.unitPrice * line.quantity,
        ))
    return items


def idempotent_order(db: Session, order_id: UUID, buyer_id: UUID, requested: dict[UUID, int]) -> Order | None:
    existing = store.get_order(db, order_id, buyer_id)
    if existing is not None and {line.product_id: line.quantity for line in existing.items} != requested:
        raise HTTPException(409, "La clave de idempotencia ya se usó con otras líneas")
    return existing


def create_order(
    db: Session, products: httpx.Client, config: Settings, actor: Identity, payload: OrderInput,
    idempotency_key: UUID | None = None,
) -> Order:
    requested = {line.productId: line.quantity for line in payload.items}
    if len(requested) != len(payload.items):
        raise HTTPException(422, "Cada producto debe aparecer una sola vez")
    order_id = order_id_for_key(actor.userId, idempotency_key) if idempotency_key else None
    if order_id is not None:
        existing = idempotent_order(db, order_id, actor.userId, requested)
        if existing is not None:
            return existing
    profile = customer.get_customer(db, actor.userId)
    if profile is None:
        raise HTTPException(409, "Registra tu perfil de facturación")

    items = build_items(payload, product_service.quote(products, payload))
    order = Order(
        user_id=actor.userId, customer_name=profile.name, customer_email=actor.email,
        customer_address=profile.address, company_name=config.company_name,
        company_tax_id=config.company_tax_id, company_address=config.company_address,
        currency=config.currency, total=sum((line.subtotal for line in items), Decimal(0)),
        items=items,
    )
    if order_id is not None:
        order.id = order_id
    db.add(order)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        if order_id is not None:
            existing = idempotent_order(db, order_id, actor.userId, requested)
            if existing is not None:
                return existing
        raise
    store.add_event(db, order, actor.userId, "CREATED")
    db.commit()
    return order


def order_scope(actor: Identity) -> UUID | None:
    if ROLE_REVIEWER in actor.roles:
        require_reviewer(actor)
        return None
    require_customer(actor)
    return actor.userId


def list_orders(db: Session, actor: Identity, offset: int, limit: int) -> list[Order]:
    return store.list_orders(db, order_scope(actor), offset, limit)


def get_order(db: Session, actor: Identity, order_id: UUID) -> Order:
    order = store.get_order(db, order_id, order_scope(actor))
    if order is None:
        raise HTTPException(404, "Orden no encontrada")
    return order


def get_events(db: Session, actor: Identity, order_id: UUID) -> list[OrderEvent]:
    events = store.list_events(db, order_id, order_scope(actor))
    if events is None:
        raise HTTPException(404, "Orden no encontrada")
    return events


def locked_order(db: Session, order_id: UUID) -> Order:
    order = store.lock_order(db, order_id)
    if order is None:
        raise HTTPException(404, "Orden no encontrada")
    return order


def approve(db: Session, products: httpx.Client, actor: Identity, order_id: UUID) -> Order:
    order = locked_order(db, order_id)
    if order.status == "PENDING":
        order.status = "APPROVING"
        store.add_event(db, order, actor.userId, "APPROVAL_STARTED", "PENDING")
        # A lost response leaves a durable in-progress state. Reject cannot race it.
        db.commit()
        order = locked_order(db, order_id)
    if order.status == "APPROVED":
        if order.decision_by != actor.userId:
            raise HTTPException(404, "Orden no encontrada")
        return order
    if order.status != "APPROVING":
        raise HTTPException(409, "La orden no admite aprobación")

    quantities = {line.product_id: line.quantity for line in order.items}
    if not product_service.allocate_stock(products, order_id, quantities):
        order.status = "PENDING"
        store.add_event(db, order, actor.userId, "APPROVAL_STOCK_CONFLICT", "APPROVING")
        db.commit()
        raise HTTPException(409, "Stock insuficiente o producto no disponible")

    order.status = "APPROVED"
    order.decision_by = actor.userId
    order.decision_at = utc_now()
    store.add_event(db, order, actor.userId, "APPROVED", "APPROVING")
    db.commit()
    return order


def reject(db: Session, actor: Identity, order_id: UUID, reason: str) -> Order:
    order = locked_order(db, order_id)
    if order.status != "PENDING":
        raise HTTPException(409, "La orden no está pendiente")
    order.status = "REJECTED"
    order.decision_by = actor.userId
    order.decision_at = utc_now()
    order.rejection_reason = reason
    store.add_event(db, order, actor.userId, "REJECTED", "PENDING")
    db.commit()
    return order
