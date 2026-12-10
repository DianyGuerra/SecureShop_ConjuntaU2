from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Query, Request
from httpx import Client
from sqlalchemy.orm import Session

from app.core.config import Settings


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


def get_users_client(request: Request) -> Client:
    return request.app.state.users


def get_products_client(request: Request) -> Client:
    return request.app.state.products


def get_settings(request: Request) -> Settings:
    return request.app.state.config


DB = Annotated[Session, Depends(get_session)]
Users = Annotated[Client, Depends(get_users_client)]
Products = Annotated[Client, Depends(get_products_client)]
Config = Annotated[Settings, Depends(get_settings)]
Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1, le=100)]
