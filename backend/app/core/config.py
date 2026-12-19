from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/po_automation"

    # AI Extraction Configuration (Milestone 3)
    LLM_EXTRACTION_ENABLED: bool = False
    LLM_PROVIDER: str = "none"  # "none", "mock", "openai", "gemini"
    LLM_API_KEY: str | None = None
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_BASE_URL: str | None = None
    LLM_TIMEOUT_SECONDS: float = 30.0

    # Security Configuration (Milestone 4)
    AUTH_ENABLED: bool = False
    AUTH_API_KEY: str | None = None
    CORS_ORIGINS: list[str] = ["*"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
