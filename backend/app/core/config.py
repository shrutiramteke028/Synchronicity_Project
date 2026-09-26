from functools import lru_cache
import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[2] / '.env', override=True)


def _database_url() -> str:
    configured = os.getenv('DATABASE_URL', '')
    if configured.startswith(('postgresql://', 'postgresql+psycopg2://')):
        return configured
    return 'postgresql+psycopg2://localhost/synchronicity'


class Settings:
    app_name: str = os.getenv('APP_NAME', 'Synchronicity API')
    database_url: str = _database_url()
    jwt_secret: str = os.getenv('JWT_SECRET', 'change-me-in-development')
    jwt_algorithm: str = os.getenv('JWT_ALGORITHM', 'HS256')
    access_token_expire_minutes: int = int(os.getenv('ACCESS_TOKEN_EXPIRE_MINUTES', '60'))


@lru_cache
def get_settings() -> Settings:
    return Settings()
