from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utc_now
from app.db.base_class import Base

if TYPE_CHECKING:
    from app.models.order_item import OrderItem


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("total > 0", name="orders_positive_total"),
        CheckConstraint("status IN ('PENDING','APPROVING','APPROVED','REJECTED')", name="orders_valid_status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("customers.user_id"), index=True)
    customer_name: Mapped[str] = mapped_column(String(150))
    customer_email: Mapped[str] = mapped_column(String(150))
    customer_address: Mapped[str] = mapped_column(String(200))
    company_name: Mapped[str] = mapped_column(String(150))
    company_tax_id: Mapped[str] = mapped_column(String(30))
    company_address: Mapped[str] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(3))
    total: Mapped[Decimal] = mapped_column(Numeric(24, 2))
    status: Mapped[str] = mapped_column(String(12), default="PENDING", index=True)
    decision_by: Mapped[UUID | None]
    decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(250))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    items: Mapped[list[OrderItem]] = relationship(lazy="selectin", order_by="OrderItem.id")
