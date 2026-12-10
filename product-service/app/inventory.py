from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import JSON, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.api.deps import get_db
from app.core.config import settings
from app.db.base_class import Base
from app.models.product import Product


class StockAllocation(Base):
    __tablename__ = "order_stock_allocations"

    order_id: Mapped[UUID] = mapped_column(primary_key=True)
    items: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False)


class StockLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    productId: UUID
    quantity: int = Field(strict=True, ge=1, le=10000)


class StockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[StockLine] = Field(min_length=1, max_length=50)


def require_order_service(x_order_service_key: Annotated[str, Header()] = ""):
    key = settings.ORDER_SERVICE_KEY
    if len(key) < 32 or not compare_digest(key.encode(), x_order_service_key.encode()):
        raise HTTPException(403, "Acceso interno requerido")


router = APIRouter(
    prefix="/internal/orders",
    dependencies=[Depends(require_order_service)],
    include_in_schema=False,
)
DB = Annotated[Session, Depends(get_db)]


def sellable_products():
    return select(Product).where(
        Product.estado.is_(True),
        Product.fecha_eliminacion.is_(None),
        Product.precio_venta > 0,
    )


def quantities(payload: StockRequest) -> dict[UUID, int]:
    result = {line.productId: line.quantity for line in payload.items}
    if len(result) != len(payload.items):
        raise HTTPException(422, "Cada producto debe aparecer una sola vez")
    return result


def check_stock(products: list[Product], requested: dict[UUID, int]):
    if len(products) != len(requested):
        raise HTTPException(409, "Un producto no existe o no está disponible")
    if any(product.stock < requested[product.id] for product in products):
        raise HTTPException(409, "Stock insuficiente")


def catalog_item(product: Product) -> dict:
    return {
        "productId": str(product.id), "sku": product.sku, "name": product.nombre,
        "unitPrice": str(product.precio_venta), "stock": product.stock,
    }


@router.get("/catalog")
def catalog(db: DB, offset: Annotated[int, Query(ge=0)] = 0,
            limit: Annotated[int, Query(ge=1, le=100)] = 50):
    statement = sellable_products().order_by(Product.nombre, Product.id).offset(offset).limit(limit)
    return [catalog_item(product) for product in db.scalars(statement)]


@router.post("/quote")
def quote(payload: StockRequest, db: DB):
    requested = quantities(payload)
    products = list(db.scalars(sellable_products().where(Product.id.in_(requested))))
    check_stock(products, requested)
    return [catalog_item(product) for product in products]


@router.put("/{order_id}/allocation", status_code=204)
def allocate(order_id: UUID, payload: StockRequest, db: DB):
    requested = quantities(payload)
    fingerprint = {str(product_id): quantity for product_id, quantity in requested.items()}
    try:
        with db.begin():
            db.add(StockAllocation(order_id=order_id, items=fingerprint))
            # The unique order ID serializes retries before any stock changes.
            db.flush()
            statement = sellable_products().where(Product.id.in_(requested)).order_by(Product.id)
            products = list(db.scalars(statement.with_for_update()))
            check_stock(products, requested)
            for product in products:
                product.stock -= requested[product.id]
    except IntegrityError:
        existing = db.get(StockAllocation, order_id)
        if existing is None:
            raise
        if existing.items != fingerprint:
            raise HTTPException(409, "La orden ya tiene otro detalle de inventario")
    return Response(status_code=204)
