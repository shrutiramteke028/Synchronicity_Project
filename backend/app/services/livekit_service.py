from __future__ import annotations

from datetime import timedelta

from livekit import api

from app.core.config import get_settings


class LiveKitConfigurationError(RuntimeError):
    """Raised when the backend cannot issue LiveKit credentials."""


class LiveKitApiError(RuntimeError):
    """Raised when LiveKit token generation fails."""


def _settings():
    settings = get_settings()
    if not settings.livekit_url or not settings.livekit_api_key or not settings.livekit_api_secret:
        raise LiveKitConfigurationError(
            'LiveKit is not configured. Set LIVEKIT_URL, LIVEKIT_API_KEY, and LIVEKIT_API_SECRET.'
        )
    return settings


def livekit_url() -> str:
    return _settings().livekit_url.strip().rstrip('/')


def create_access_token(room_name: str, user_id: int, user_name: str, expires_in_seconds: int) -> str:
    settings = _settings()
    try:
        ttl = timedelta(seconds=max(60, expires_in_seconds))
        return (
            api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
            .with_identity(str(user_id))
            .with_name(user_name)
            .with_ttl(ttl)
            .with_grants(
                api.VideoGrants(
                    room_join=True,
                    room=room_name,
                    can_publish=True,
                    can_subscribe=True,
                    can_publish_data=True,
                )
            )
            .to_jwt()
        )
    except Exception as exc:
        raise LiveKitApiError('LiveKit could not issue an access token.') from exc
