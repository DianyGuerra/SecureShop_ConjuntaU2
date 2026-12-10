from uuid import UUID, uuid5


def order_id_for_key(buyer_id: UUID, key: UUID) -> UUID:
    """Scope a stable order identifier to the authenticated buyer."""
    return uuid5(buyer_id, f"secureshop:orders:create:{key}")
