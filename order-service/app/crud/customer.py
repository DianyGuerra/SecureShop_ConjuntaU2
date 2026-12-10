from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.schemas.customer import Profile


def get_customer(db: Session, user_id: UUID) -> Customer | None:
    return db.get(Customer, user_id)


def save_customer(db: Session, user_id: UUID, payload: Profile) -> None:
    customer = get_customer(db, user_id)
    if customer is None:
        db.add(Customer(user_id=user_id, **payload.model_dump()))
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()
            customer = get_customer(db, user_id)
            if customer is None:
                raise
    customer.name = payload.name
    customer.address = payload.address
    db.commit()
