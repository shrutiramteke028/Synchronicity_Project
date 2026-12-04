from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import GoogleCalendarConnection, User

GOOGLE_AUTH_ENDPOINT = 'https://accounts.google.com/o/oauth2/v2/auth'
GOOGLE_TOKEN_ENDPOINT = 'https://oauth2.googleapis.com/token'
GOOGLE_FREE_BUSY_ENDPOINT = 'https://www.googleapis.com/calendar/v3/freeBusy'
GOOGLE_SCOPE = 'https://www.googleapis.com/auth/calendar.freebusy'


class GoogleCalendarConfigurationError(RuntimeError):
    pass


class GoogleCalendarAuthorizationError(RuntimeError):
    pass


def _settings():
    settings = get_settings()
    missing = [
        name
        for name, value in (
            ('GOOGLE_CLIENT_ID', settings.google_client_id),
            ('GOOGLE_CLIENT_SECRET', settings.google_client_secret),
            ('GOOGLE_REDIRECT_URI', settings.google_redirect_uri),
            ('GOOGLE_TOKEN_ENCRYPTION_KEY', settings.google_token_encryption_key),
        )
        if not value
    ]
    if missing:
        raise GoogleCalendarConfigurationError(
            'Google Calendar is not configured. Set: ' + ', '.join(missing)
        )
    return settings


def _fernet() -> Fernet:
    try:
        return Fernet(_settings().google_token_encryption_key.encode())
    except (ValueError, TypeError) as exc:
        raise GoogleCalendarConfigurationError(
            'GOOGLE_TOKEN_ENCRYPTION_KEY must be a valid Fernet key.'
        ) from exc


def create_oauth_state(user: User) -> str:
    settings = _settings()
    now = datetime.now(timezone.utc)
    payload = {
        'sub': str(user.id),
        'purpose': 'google_calendar_connect',
        'iat': now,
        'exp': now + timedelta(minutes=10),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_oauth_state(state: str) -> int:
    settings = get_settings()
    try:
        payload = jwt.decode(state, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get('purpose') != 'google_calendar_connect':
            raise ValueError
        return int(payload['sub'])
    except (JWTError, KeyError, TypeError, ValueError) as exc:
        raise GoogleCalendarAuthorizationError('The Google authorization state is invalid or expired.') from exc


def authorization_url(user: User) -> str:
    settings = _settings()
    state = create_oauth_state(user)
    query = urlencode(
        {
            'client_id': settings.google_client_id,
            'redirect_uri': settings.google_redirect_uri,
            'response_type': 'code',
            'scope': GOOGLE_SCOPE,
            'access_type': 'offline',
            'prompt': 'consent',
            'include_granted_scopes': 'true',
            'state': state,
        }
    )
    return f'{GOOGLE_AUTH_ENDPOINT}?{query}'


def exchange_code(code: str) -> dict:
    settings = _settings()
    try:
        response = httpx.post(
            GOOGLE_TOKEN_ENDPOINT,
            data={
                'code': code,
                'client_id': settings.google_client_id,
                'client_secret': settings.google_client_secret,
                'redirect_uri': settings.google_redirect_uri,
                'grant_type': 'authorization_code',
            },
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise GoogleCalendarAuthorizationError('Google authorization is currently unavailable.') from exc
    if response.status_code >= 400:
        raise GoogleCalendarAuthorizationError('Google authorization was not completed.')
    data = response.json()
    if not data.get('refresh_token'):
        raise GoogleCalendarAuthorizationError(
            'Google did not return a refresh token. Disconnect and reconnect with offline access.'
        )
    return data


def persist_connection(
    db: Session,
    user_id: int,
    refresh_token: str,
    account_identifier: str | None = None,
) -> GoogleCalendarConnection:
    connection = db.scalar(
        select(GoogleCalendarConnection).where(
            GoogleCalendarConnection.user_id == user_id,
        )
    )
    if connection is None:
        connection = GoogleCalendarConnection(
            user_id=user_id,
            google_account_identifier=account_identifier,
            encrypted_refresh_token=_fernet().encrypt(refresh_token.encode()).decode(),
        )
        db.add(connection)
    else:
        if account_identifier is not None:
            connection.google_account_identifier = account_identifier
        connection.encrypted_refresh_token = _fernet().encrypt(refresh_token.encode()).decode()
    db.commit()
    db.refresh(connection)
    return connection


def connection_is_usable(connection: GoogleCalendarConnection | None) -> bool:
    """Check local token integrity without making a network request."""
    if connection is None or not connection.encrypted_refresh_token:
        return False
    try:
        decrypt_refresh_token(connection)
    except (GoogleCalendarAuthorizationError, GoogleCalendarConfigurationError):
        return False
    return True


def decrypt_refresh_token(connection: GoogleCalendarConnection) -> str:
    try:
        return _fernet().decrypt(connection.encrypted_refresh_token.encode()).decode()
    except (InvalidToken, UnicodeDecodeError) as exc:
        raise GoogleCalendarAuthorizationError('Stored Google authorization is invalid.') from exc


def access_token_for(connection: GoogleCalendarConnection) -> str:
    settings = _settings()
    try:
        response = httpx.post(
            GOOGLE_TOKEN_ENDPOINT,
            data={
                'client_id': settings.google_client_id,
                'client_secret': settings.google_client_secret,
                'refresh_token': decrypt_refresh_token(connection),
                'grant_type': 'refresh_token',
            },
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise GoogleCalendarAuthorizationError('Google Calendar is currently unavailable.') from exc
    if response.status_code >= 400:
        raise GoogleCalendarAuthorizationError(
            'Google Calendar authorization expired or was revoked. Please reconnect.'
        )
    token = response.json().get('access_token')
    if not token:
        raise GoogleCalendarAuthorizationError('Google did not return a usable access token.')
    return token


def fetch_free_busy(
    connection: GoogleCalendarConnection,
    time_min: datetime,
    time_max: datetime,
) -> list[dict[str, datetime]]:
    token = access_token_for(connection)
    try:
        response = httpx.post(
            GOOGLE_FREE_BUSY_ENDPOINT,
            headers={'Authorization': f'Bearer {token}'},
            json={
                'timeMin': time_min.astimezone(timezone.utc).isoformat(),
                'timeMax': time_max.astimezone(timezone.utc).isoformat(),
                'items': [{'id': 'primary'}],
            },
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise GoogleCalendarAuthorizationError(
            'Google Calendar is currently unavailable. Your manual availability is still active.'
        ) from exc
    if response.status_code >= 400:
        raise GoogleCalendarAuthorizationError(
            'Google Calendar is currently unavailable. Your manual availability is still active.'
        )
    busy = response.json().get('calendars', {}).get('primary', {}).get('busy', [])
    intervals: list[dict[str, datetime]] = []
    for item in busy:
        try:
            start = datetime.fromisoformat(item['start'].replace('Z', '+00:00'))
            end = datetime.fromisoformat(item['end'].replace('Z', '+00:00'))
        except (KeyError, TypeError, ValueError):
            continue
        intervals.append({'start': start, 'end': end})
    return intervals
