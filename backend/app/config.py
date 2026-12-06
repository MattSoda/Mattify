from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str = ""
    bot_username: str = ""
    storage_channel_id: int | None = None
    webapp_url: str = ""
    bot_webhook_url: str = ""
    database_url: str = "postgresql+asyncpg://mattify:mattify@localhost:5432/mattify"
    redis_url: str = "redis://localhost:6379/0"
    audd_api_key: str = ""
    arq_queue_name: str = "mattify:arq"
    environment: str = Field(default="development", validation_alias="ENVIRONMENT")


@lru_cache
def get_settings() -> Settings:
    return Settings()
