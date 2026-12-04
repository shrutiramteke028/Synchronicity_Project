from functools import lru_cache
import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[2] / '.env', override=True)


def _database_url() -> str:
    configured = os.getenv('DATABASE_URL', '')
    if configured.startswith(('postgresql://', 'postgresql+psycopg2://')):
        return configured
    return 'postgresql+psycopg2://localhost/synchronicity_dev'


class Settings:
    app_name: str = os.getenv('APP_NAME', 'Synchronicity API')
    database_url: str = _database_url()
    jwt_secret: str = os.getenv('JWT_SECRET', 'change-me-in-development')
    jwt_algorithm: str = os.getenv('JWT_ALGORITHM', 'HS256')
    access_token_expire_minutes: int = int(os.getenv('ACCESS_TOKEN_EXPIRE_MINUTES', '60'))
    google_client_id: str = os.getenv('GOOGLE_CLIENT_ID', '')
    google_client_secret: str = os.getenv('GOOGLE_CLIENT_SECRET', '')
    google_redirect_uri: str = os.getenv('GOOGLE_REDIRECT_URI', '')
    google_token_encryption_key: str = os.getenv('GOOGLE_TOKEN_ENCRYPTION_KEY', '')
    google_success_redirect_uri: str = os.getenv('GOOGLE_SUCCESS_REDIRECT_URI', '')
    firebase_service_account_path: str = os.getenv('FIREBASE_SERVICE_ACCOUNT_PATH', '')
    firebase_project_id: str = os.getenv('FIREBASE_PROJECT_ID', 'synchronicity-app-0505')
    daily_api_key: str = os.getenv('DAILY_API_KEY', '')
    daily_domain: str = os.getenv('DAILY_DOMAIN', '')
    daily_token_expiry_seconds: int = int(os.getenv('DAILY_TOKEN_EXPIRY_SECONDS', '3600'))


@lru_cache
def get_settings() -> Settings:
    return Settings()
