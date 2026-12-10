from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.base import Input


class Line(Input):
    productId: UUID
    quantity: int = Field(strict=True, ge=1, le=10000)


class OrderInput(Input):
    items: list[Line] = Field(min_length=1, max_length=50)


class Reject(Input):
    reason: str = Field(min_length=2, max_length=250)


class OrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: UUID
    sku: str
    name: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal


class ReviewerOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    created_at: datetime
    currency: str
    total: Decimal
    items: list[OrderLineRead]


class OrderRead(ReviewerOrderRead):
    user_id: UUID
    customer_name: str
    customer_email: str
    customer_address: str
    company_name: str
    company_tax_id: str
    company_address: str
    decision_by: UUID | None
    decision_at: datetime | None
    rejection_reason: str | None


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    actor_id: UUID
    action: str
    previous_status: str | None
    status: str
    request_id: str | None = None
    created_at: datetime
