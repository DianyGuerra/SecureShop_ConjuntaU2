from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.base import Input


class Identity(BaseModel):
    userId: UUID
    email: str = Field(min_length=1, max_length=150)
    username: str = Field(min_length=1, max_length=50)
    roles: list[str]


class Login(Input):
    identifier: str = Field(min_length=1, max_length=150)
    password: Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=128)]


class NewUser(Input):
    cedula: str = Field(pattern=r"^[0-9]{10}$")
    nombres: str = Field(min_length=2, max_length=100)
    apellidos: str = Field(min_length=2, max_length=100)
    fechaNacimiento: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    username: str = Field(min_length=4, max_length=50)
    email: str = Field(min_length=3, max_length=150)
    telefono: str = Field(pattern=r"^[0-9]{10}$")
    password: Annotated[str, StringConstraints(strip_whitespace=False, min_length=12, max_length=128)]
