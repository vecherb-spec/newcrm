from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "LED Ops"
    environment: str = "development"
    secret_key: SecretStr = SecretStr("development-only-secret-key-change-me")
    access_token_expire_minutes: int = 480
    database_url: str = "postgresql+asyncpg://ledops:ledops@localhost:5432/ledops"
    redis_url: str = "redis://localhost:6379/0"
    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    telegram_webhook_secret: SecretStr | None = None
    max_webhook_secret: SecretStr | None = None
    radist_api_key: SecretStr | None = None
    radist_company_id: int = 207300
    radist_webhook_secret: SecretStr | None = None
    radist_connection_max: int = 90867
    radist_connection_telegram: int = 90868
    xai_api_key: SecretStr | None = None
    xai_base_url: str = "https://api.x.ai/v1"
    xai_model: str = "grok-4"
    dadata_api_key: SecretStr | None = None
    boss_webhook_url: str | None = None
    boss_webhook_secret: SecretStr | None = None
    boss_webhook_proxy: str | None = None
    assistant_api_token: SecretStr | None = None
    assistant_feed_key: SecretStr | None = None
    admin_email: str | None = None
    admin_password: SecretStr | None = None
    admin_full_name: str = "Администратор"
    seed_demo: bool = False
    yandex_imap_user: str | None = None
    yandex_app_password: SecretStr | None = None
    vk_group_token: SecretStr | None = None
    vk_confirmation_code: SecretStr | None = None
    vk_secret: SecretStr | None = None
    document_storage_dir: str = "storage/documents"

    @model_validator(mode="after")
    def reject_default_production_secret(self) -> "Settings":
        if (
            self.environment.casefold() == "production"
            and self.secret_key.get_secret_value() == "development-only-secret-key-change-me"
        ):
            raise ValueError("SECRET_KEY must be replaced in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
