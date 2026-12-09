"""Official-source annual Indian observances, greetings, and India-date helpers.

The annual dates live in ``backend/data/indian_festivals.json`` so yearly
calendar updates do not require frontend or Python code changes. Only records
marked ``verified`` are returned to the banner API and notification scheduler.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

INDIA_TIMEZONE = ZoneInfo('Asia/Kolkata')
_DATA_PATH = Path(__file__).resolve().parents[2] / 'data' / 'indian_festivals.json'


@dataclass(frozen=True)
class FamilyEvent:
    key: str
    name: str
    day: date
    greeting: str
    category: str
    date_status: str = 'verified'
    note: str = ''
    sources: tuple[str, ...] = ()


def _annual_data() -> dict:
    with _DATA_PATH.open(encoding='utf-8') as source:
        data = json.load(source)
    if data.get('schema_version') != 1 or data.get('reference_timezone') != 'Asia/Kolkata':
        raise ValueError(f'Unsupported Indian festival dataset schema: {_DATA_PATH}')
    if not isinstance(data.get('years'), dict):
        raise ValueError(f'Festival dataset must contain a years object: {_DATA_PATH}')
    return data


def events_on(day: date) -> list[FamilyEvent]:
    """Return officially verified events on an Indian calendar date.

    Unverified and moon-sighting-pending records remain in the data file for
    review, but are deliberately invisible to both the Home banner and sender.
    """
    year_events = _annual_data()['years'].get(str(day.year), [])
    events: list[FamilyEvent] = []
    for record in year_events:
        if record.get('date_status') != 'verified':
            continue
        event_day = date.fromisoformat(record['date'])
        sources = record.get('sources') or []
        if event_day.year != day.year or not sources:
            raise ValueError(f'Invalid verified festival date/source for {record.get("key")}')
        if event_day != day:
            continue
        events.append(FamilyEvent(
            key=record['key'],
            name=record['name'],
            day=event_day,
            greeting=record['greeting'],
            category=record['category'],
            date_status='verified',
            note=record.get('note', ''),
            sources=tuple(sources),
        ))
    return events


def india_today(now: datetime | None = None) -> date:
    """Return the date in India, regardless of host or member timezone."""
    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(INDIA_TIMEZONE).date()
