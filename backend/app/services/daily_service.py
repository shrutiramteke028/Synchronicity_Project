from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.core.config import get_settings


class DailyConfigurationError(RuntimeError):
    pass


class DailyApiError(RuntimeError):
    pass


def _settings():
    settings = get_settings()
    if not settings.daily_api_key or not settings.daily_domain:
        raise DailyConfigurationError('Daily.co is not configured. Set DAILY_API_KEY and DAILY_DOMAIN.')
    return settings


def room_url(room_name: str) -> str:
    domain = _settings().daily_domain.strip().rstrip('/')
    if domain.startswith('http://') or domain.startswith('https://'):
        return f'{domain}/{room_name}'
    return f'https://{domain}/{room_name}'


def _request(method: str, path: str, payload: dict | None = None) -> dict:
    settings = _settings()
    try:
        response = httpx.request(
            method,
            f'https://api.daily.co/v1{path}',
            headers={'Authorization': f'Bearer {settings.daily_api_key}', 'Content-Type': 'application/json'},
            json=payload,
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise DailyApiError('Daily.co is currently unavailable.') from exc
    if response.status_code >= 400:
        detail = response.json().get('info') if response.headers.get('content-type', '').startswith('application/json') else None
        raise DailyApiError(detail or 'Daily.co rejected the request.')
    try:
        return response.json()
    except ValueError as exc:
        raise DailyApiError('Daily.co returned an invalid response.') from exc


def create_private_room(room_name: str, expires_at: datetime, max_participants: int) -> dict:
    return _request(
        'POST',
        '/rooms',
        {
            'name': room_name,
            'privacy': 'private',
            'properties': {
                'exp': int(expires_at.astimezone(timezone.utc).timestamp()),
                'max_participants': max(2, min(max_participants, 200)),
                'enable_prejoin_ui': True,
                'start_video_off': False,
                'start_audio_off': False,
                'eject_at_room_exp': True,
            },
        },
    )


def create_meeting_token(room_name: str, user_id: int, user_name: str, expires_at: datetime) -> str:
    payload = _request(
        'POST',
        '/meeting-tokens',
        {
            'properties': {
                'room_name': room_name,
                'user_id': str(user_id),
                'user_name': user_name,
                'exp': int(expires_at.astimezone(timezone.utc).timestamp()),
                'eject_at_token_exp': True,
            },
        },
    )
    token = payload.get('token')
    if not token:
        raise DailyApiError('Daily.co did not return a meeting token.')
    return token
