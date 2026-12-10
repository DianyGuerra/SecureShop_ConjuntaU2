from fastapi import APIRouter

from app.api.v1.endpoints import accounts, catalog, customers, orders

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(customers.router)
api_router.include_router(catalog.router)
api_router.include_router(orders.router)
api_router.include_router(accounts.router)
