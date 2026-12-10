from pydantic import Field

from app.schemas.base import Input


class Profile(Input):
    name: str = Field(min_length=2, max_length=150)
    address: str = Field(min_length=2, max_length=200)
