from re import fullmatch
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, FilePath, SecretStr, model_validator
from sqlalchemy import URL


class Settings(BaseSettings):

    APP_NAME: str = "product-service"
    APP_VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    ENABLE_SEED: bool = False
    ORDER_SERVICE_KEY: str = Field(default="", min_length=0, max_length=256)
    REQUEST_BODY_MAX_BYTES: int = Field(default=16384, ge=1, le=1048576)
    REQUEST_BODY_TIMEOUT: float = Field(default=5, gt=0, le=60)
    REQUEST_BODY_CONCURRENCY: int = Field(default=32, ge=1, le=1024)

    # ==========================================
    # PostgreSQL
    # ==========================================

    DB_HOST: str
    DB_PORT: int
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: str

    # ==========================================
    # User Service
    # ==========================================

    USER_SERVICE_URL: str = "http://127.0.0.1:3001"
    USER_SERVICE_CA_FILE: FilePath | None = None
    PRODUCTS_IDENTITY_KEY: SecretStr | None = Field(default=None, min_length=32, max_length=256)

    USER_SERVICE_AUTH_ME_PATH: str = "/api/v1/auth/me"

    USER_SERVICE_TIMEOUT_SECONDS: float = Field(default=3.0, gt=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
    )

    @model_validator(mode="after")
    def validate_identity_relay(self):
        if self.PRODUCTS_IDENTITY_KEY:
            if urlsplit(self.USER_SERVICE_URL).scheme != "https":
                raise ValueError("La clave de integración con Usuarios requiere HTTPS")
            key = self.PRODUCTS_IDENTITY_KEY.get_secret_value()
            if not fullmatch(r"[!-~]{32,256}", key) or key == self.ORDER_SERVICE_KEY:
                raise ValueError("La clave de identidad debe ser ASCII visible y distinta de la clave de inventario")
        return self

    @property
    def DATABASE_URL(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )


settings = Settings()
