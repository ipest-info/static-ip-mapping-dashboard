from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    gost_api_url: str = "http://127.0.0.1:18080"
    gost_api_user: str = "user"
    gost_api_pass: str = "pass"
    secret_key: str = "change-me-in-production"
    admin_user: str = "admin"
    admin_password: str = "admin123"

    class Config:
        env_file = ".env"


settings = Settings()
