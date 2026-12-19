from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Medialive CRM"
    environment: str = "development"
    secret_key: SecretStr = SecretStr("development-only-secret-key-change-me")
    access_token_expire_minutes: int = 60 * 24 * 7
    cookie_name: str = "ml_session"
    cookie_secure: bool = False
    database_url: str = "postgresql+asyncpg://medialive:medialive@localhost:5432/medialive_v2"
    redis_url: str = "redis://localhost:6379/1"
    admin_email: str = "owner@medialive.ru"
    admin_login: str = "owner"
    admin_password: SecretStr = SecretStr("change-me-now-12")
    admin_full_name: str = "Руководитель"
    storage_dir: str = "/data/storage"
    storage_quota_bytes: int = 8 * 1024 * 1024 * 1024
    storage_provider: str = "local"
    catalog_path: str | None = None
    price_history_dir: str | None = None
    cbr_rate_override: float | None = None

    max_bridge_url: str = "http://127.0.0.1:8796"
    tg_bridge_url: str = "http://127.0.0.1:8795"
    bridge_token: SecretStr | None = None
    marquiz_chat_id: str = "-4810652931"

    yandex_imap_host: str = "imap.yandex.ru"
    yandex_imap_port: int = 993
    yandex_smtp_host: str = "smtp.yandex.ru"
    yandex_smtp_port: int = 465
    yandex_imap_user: str = "info@medialive.ru"
    yandex_app_password: SecretStr | None = None

    tbank_token: SecretStr | None = None
    tbank_account: str | None = None
    bidzaar_token: SecretStr | None = None
    bidzaar_base_url: str = "https://api.bidzaar.com"
    diadoc_token: SecretStr | None = None
    yandex_disk_token: SecretStr | None = None

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    assistant_telegram_chat_id: str | None = None
    assistant_webhook_url: str | None = None
    assistant_api_key: SecretStr | None = None
    backup_dir: str = "/data/backups"
    ip_bank_account: str | None = None
    ip_corr_account: str | None = None

    @model_validator(mode="after")
    def reject_default_production_secret(self) -> "Settings":
        if self.environment.casefold() == "production":
            if self.secret_key.get_secret_value() == "development-only-secret-key-change-me":
                raise ValueError("SECRET_KEY must be replaced in production")
            if len(self.secret_key.get_secret_value()) < 32:
                raise ValueError("SECRET_KEY must be at least 32 characters")
        return self

    @property
    def origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
