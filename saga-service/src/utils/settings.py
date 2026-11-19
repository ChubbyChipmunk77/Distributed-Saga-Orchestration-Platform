from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DB_CONNECTION: str
    RABBITMQ_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    EXP_MIN: int = 60
    ENCRYPTION_KEY: str
    DEV_MODE: bool = False

    LEASE_SECONDS: int = 30
    ENGINE_IDLE_SECONDS: float = 0.5
    WEBHOOK_MAX_AGE_SECONDS: int = 86_400
    WEBHOOK_BASE_BACKOFF_SECONDS: float = 5
    WEBHOOK_MAX_BACKOFF_SECONDS: float = 3600
    WEBHOOK_REQUEUE_SECONDS: int = 60
    WEBHOOK_QUEUE: str = "harmony.webhooks"

settings = Settings()  # pyright: ignore[reportCallIssue]
