from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class ProductQuote(BaseModel):
    productId: UUID
    sku: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=150)
    unitPrice: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    stock: int = Field(ge=0)
