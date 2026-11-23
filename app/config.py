from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    secret_key: str
    email_hmac_key: str
    access_token_ttl_min: int = 60

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()