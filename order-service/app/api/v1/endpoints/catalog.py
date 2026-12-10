from fastapi import APIRouter

from app.api.deps import Limit, Offset, Products
from app.clients import product_service
from app.schemas.product import ProductQuote
from app.security.dependencies import CustomerActor

router = APIRouter()


@router.get("/catalog", response_model=list[ProductQuote])
def list_catalog(products: Products, actor: CustomerActor, offset: Offset = 0, limit: Limit = 50):
    return product_service.list_catalog(products, offset, limit)
