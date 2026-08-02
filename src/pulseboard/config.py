from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "PulseBoard"
    env: str = "local"
    debug: bool = True
    secret_key: str = "dev-only-change-me-in-production-32chars"
    access_token_minutes: int = 30
    database_url: str = "postgresql+asyncpg://pulseboard:pulseboard@127.0.0.1:5433/pulseboard"
    redis_url: str = "redis://127.0.0.1:6380/0"
    cors_origins: str = "http://localhost:3000"
    rate_limit_per_minute: int = 120
    ingest_rate_limit_per_minute: int = 600

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
