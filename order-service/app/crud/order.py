from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.middleware.request_id import request_id
from app.models.order import Order
from app.models.order_event import OrderEvent


def visible_orders(owner_id: UUID | None):
    query = select(Order)
    if owner_id is None:
        return query.where(Order.status.in_(("PENDING", "APPROVING")))
    return query.where(Order.user_id == owner_id)


def list_orders(
    db: Session,
    owner_id: UUID | None,
    offset: int,
    limit: int,
) -> list[Order]:
    query = visible_orders(owner_id)
    return list(db.scalars(query.order_by(Order.created_at.desc(), Order.id).offset(offset).limit(limit)))


def get_order(db: Session, order_id: UUID, owner_id: UUID | None) -> Order | None:
    return db.scalar(visible_orders(owner_id).where(Order.id == order_id))


def lock_order(db: Session, order_id: UUID) -> Order | None:
    query = select(Order).where(Order.id == order_id).with_for_update()
    return db.scalar(query.execution_options(populate_existing=True))


def list_events(db: Session, order_id: UUID, owner_id: UUID | None) -> list[OrderEvent] | None:
    query = (
        visible_orders(owner_id).with_only_columns(Order.id, OrderEvent)
        .outerjoin(OrderEvent, OrderEvent.order_id == Order.id)
        .where(Order.id == order_id).order_by(OrderEvent.id)
    )
    rows = db.execute(query).all()
    if not rows:
        return None
    return [event for _, event in rows if event is not None]


def add_event(db: Session, order: Order, actor_id: UUID, action: str, previous: str | None = None) -> None:
    db.add(OrderEvent(order_id=order.id, actor_id=actor_id, action=action,
                      previous_status=previous, status=order.status, request_id=request_id.get()))
