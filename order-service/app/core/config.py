from ipaddress import ip_address
from re import fullmatch
from typing import Literal

from pydantic import Field, FilePath, HttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    user_service_url: HttpUrl = HttpUrl("http://127.0.0.1:3001")
    product_service_url: HttpUrl = HttpUrl("http://127.0.0.1:8000")
    order_service_key: SecretStr = Field(min_length=32, max_length=256)
    orders_identity_key: SecretStr | None = Field(default=None, min_length=32, max_length=256)
    upstream_ca_file: FilePath | None = None
    db_host: str = "127.0.0.1"
    db_port: int = 5434
    db_name: str = "order_db"
    db_user: str = "order_runtime"
    db_password: SecretStr
    company_name: str = Field(min_length=2, max_length=150)
    company_tax_id: str = Field(min_length=1, max_length=30)
    company_address: str = Field(min_length=1, max_length=200)
    currency: Literal["USD"] = "USD"
    request_limit: int = Field(default=120, ge=1)
    request_body_timeout: float = Field(default=5, gt=0, le=60)
    request_body_concurrency: int = Field(default=32, ge=1, le=1024)

    @field_validator("user_service_url", "product_service_url")
    @classmethod
    def require_tls_outside_loopback(cls, url: HttpUrl) -> HttpUrl:
        if url.scheme == "http":
            try:
                loopback = ip_address((url.host or "").strip("[]")).is_loopback
            except ValueError:
                loopback = False
            if not loopback:
                raise ValueError("Los servicios remotos requieren HTTPS")
        return url

    @model_validator(mode="after")
    def require_tls_for_integration_key(self):
        if self.orders_identity_key:
            if self.user_service_url.scheme != "https":
                raise ValueError("La clave de integración con Usuarios requiere HTTPS")
            key = self.orders_identity_key.get_secret_value()
            if not fullmatch(r"[!-~]{32,256}", key) or key == self.order_service_key.get_secret_value():
                raise ValueError("La clave de identidad debe ser ASCII visible y distinta de la clave de inventario")
        return self

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg", username=self.db_user,
            password=self.db_password.get_secret_value(), host=self.db_host,
            port=self.db_port, database=self.db_name,
        )
