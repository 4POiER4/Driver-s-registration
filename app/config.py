from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Контроль документов автопарка"
    database_url: str = "sqlite:///./drivers.db"
    secret_key: str = "development-secret-change-me"
    access_token_expire_minutes: int = 480
    warning_days: int = 60
    critical_days: int = 30
    admin_username: str = "admin"
    admin_password: str = "admin12345"
    checker_username: str = "checker"
    checker_password: str = "checker12345"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
