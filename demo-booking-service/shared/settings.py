from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DB_SERVER: str = "postgresql+psycopg://harmony:harmony@127.0.0.1:5432"
    SIGNING_SECRET: str = ""  # tenant secret, signs step calls
    WEBHOOK_SECRET: str = ""  # endpoint secret, signs webhooks
    HANG_SECONDS: float = 4  # longer than the step timeout in the demo definitions

def get_settings() -> Settings:
    # read on every call, seed.py writes the secrets after the services have started
    return Settings()
