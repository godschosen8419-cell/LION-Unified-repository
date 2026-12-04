"""Server-side configuration for the BERGAN gateway."""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    """Runtime settings; provider credentials stay on the backend only."""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "LION Unified Chat — BERGAN"
    environment: str = "development"
    odds_api_key: str = ""
    sports_data_api_key: str = ""
    weather_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    watchmode_api_key: str = ""
    cors_origins: str = ""

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

@lru_cache
def get_settings() -> Settings:
    return Settings()
