from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    secret_key: str
    email_hmac_key: str
    access_token_ttl_min: int = 60

    yandex_client_id: str = ""
    yandex_admin_login: str = ""
    site_origin: str = "https://medicina.storozhq.ru"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()