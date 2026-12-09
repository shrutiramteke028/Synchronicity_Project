from __future__ import annotations

import httpx

from app.core.config import get_settings


def timezone_for_coordinates(latitude: float, longitude: float) -> str | None:
    """Resolve coordinates through the configured IANA timezone lookup service."""
    template = get_settings().timezone_lookup_url
    url = template.format(latitude=latitude, longitude=longitude)
    try:
        response = httpx.get(url, timeout=5.0, follow_redirects=True)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    timezone = payload.get('timeZone') or payload.get('timezone') or payload.get('iana_timezone')
    return timezone if isinstance(timezone, str) and timezone else None
