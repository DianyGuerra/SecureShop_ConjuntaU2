from fastapi import APIRouter, HTTPException

from app.api.deps import DB
from app.crud import customer
from app.schemas.customer import Profile
from app.security.dependencies import CustomerActor

router = APIRouter(prefix="/customers")


@router.put("/me", response_model=Profile)
def save_profile(payload: Profile, actor: CustomerActor, db: DB):
    customer.save_customer(db, actor.userId, payload)
    return payload


@router.get("/me", response_model=Profile)
def get_profile(actor: CustomerActor, db: DB):
    profile = customer.get_customer(db, actor.userId)
    if profile is None:
        raise HTTPException(404, "Registra tu perfil de facturación")
    return Profile(name=profile.name, address=profile.address)
