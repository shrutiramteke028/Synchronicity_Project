from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.models import AvailabilityStatus, GoogleCalendarConnection, User
from app.services.google_calendar_service import (
    GoogleCalendarAuthorizationError,
    fetch_free_busy,
    connection_is_usable,
)

POLICY = {
    'coverage': 45,
    'availability_quality': 15,
    'sleep_fit': 20,
    'timezone_convenience': 10,
    'duration': 10,
}
SLEEP_START = 22
SLEEP_END = 7
DEFAULT_SLEEP_START_MINUTES = SLEEP_START * 60
DEFAULT_SLEEP_END_MINUTES = SLEEP_END * 60
PREFERRED_START = 8
PREFERRED_END = 20
SLOT_MINUTES = 30
WINDOW_MINUTES = 60


@dataclass(frozen=True)
class MemberInput:
    user: User
    busy_intervals: tuple[tuple[datetime, datetime], ...]


@dataclass(frozen=True)
class ScoredWindow:
    start: datetime
    end: datetime
    score: float
    available_members: int
    total_members: int
    timezones: tuple[str, ...]
    conflicts: tuple[str, ...]
    explanation: tuple[str, ...]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _overlaps(start: datetime, end: datetime, interval: tuple[datetime, datetime]) -> bool:
    return _as_utc(interval[0]) < end and _as_utc(interval[1]) > start


def _local_hour(value: datetime, tz_name: str) -> float:
    local = value.astimezone(ZoneInfo(tz_name))
    return local.hour + local.minute / 60


def _sleeping(
    value: datetime,
    tz_name: str,
    sleep_start_minutes: int | None = None,
    sleep_end_minutes: int | None = None,
) -> bool:
    local = value.astimezone(ZoneInfo(tz_name))
    minute_of_day = local.hour * 60 + local.minute
    start = sleep_start_minutes if sleep_start_minutes is not None else DEFAULT_SLEEP_START_MINUTES
    end = sleep_end_minutes if sleep_end_minutes is not None else DEFAULT_SLEEP_END_MINUTES
    if start < end:
        return start <= minute_of_day < end
    return minute_of_day >= start or minute_of_day < end


def _preferred(value: datetime, tz_name: str) -> bool:
    hour = _local_hour(value, tz_name)
    return PREFERRED_START <= hour < PREFERRED_END


def _member_available(member: MemberInput, start: datetime, end: datetime) -> bool:
    user = member.user
    if user.emergency_busy or user.availability == AvailabilityStatus.BUSY:
        return False
    return not any(_overlaps(start, end, interval) for interval in member.busy_intervals)


def _round_up(value: datetime, minutes: int) -> datetime:
    epoch = int(value.timestamp())
    step = minutes * 60
    return datetime.fromtimestamp(((epoch + step - 1) // step) * step, tz=timezone.utc)


def _score_window(
    members: list[MemberInput],
    start: datetime,
    end: datetime,
) -> ScoredWindow:
    available = [member for member in members if _member_available(member, start, end)]
    sleeping = [
        member
        for member in members
        if _sleeping(
            start,
            member.user.current_timezone,
            member.user.sleep_start_minutes,
            member.user.sleep_end_minutes,
        )
    ]
    preferred_count = sum(
        _preferred(start, member.user.current_timezone) for member in available
    )
    quality = sum(
        1 if member.user.availability == AvailabilityStatus.AVAILABLE else 0.5
        for member in available
    )
    total = len(members)
    coverage = len(available) / total if total else 0
    quality_ratio = quality / total if total else 0
    sleep_ratio = 1 - (len(sleeping) / total if total else 1)
    preferred_ratio = preferred_count / len(available) if available else 0
    duration_ratio = min((end - start).total_seconds() / 3600 / 1.0, 1.0)
    score = 100 * (
        POLICY['coverage'] / 100 * coverage
        + POLICY['availability_quality'] / 100 * quality_ratio
        + POLICY['sleep_fit'] / 100 * sleep_ratio
        + POLICY['timezone_convenience'] / 100 * preferred_ratio
        + POLICY['duration'] / 100 * duration_ratio
    )
    conflicts = []
    for member in members:
        if member not in available:
            if member.user.emergency_busy:
                conflicts.append(f'{member.user.name}: Emergency Busy')
            elif member.user.availability == AvailabilityStatus.BUSY:
                conflicts.append(f'{member.user.name}: manual BUSY')
            else:
                conflicts.append(f'{member.user.name}: calendar conflict')
        if member in sleeping:
            conflicts.append(f'{member.user.name}: sleep schedule')
    explanation = [
        f'{len(available)} of {total} family members are available',
        f'{preferred_count} available member(s) are in preferred local hours',
    ]
    if not conflicts:
        explanation.append('No Google Calendar or manual availability conflicts were detected')
    else:
        explanation.append(f'{len(conflicts)} scheduling conflict(s) were detected')
    if sleeping:
        explanation.append('Sleep schedule conflicts were included in the score')
    explanation.append('The window is one hour long and evaluated in each member\'s local timezone')
    return ScoredWindow(
        start=start,
        end=end,
        score=round(max(0, min(100, score)), 2),
        available_members=len(available),
        total_members=total,
        timezones=tuple(sorted({member.user.current_timezone for member in members})),
        conflicts=tuple(conflicts),
        explanation=tuple(explanation),
    )


def _deduplicate(windows: list[ScoredWindow], limit: int = 10) -> list[ScoredWindow]:
    selected: list[ScoredWindow] = []
    for window in sorted(windows, key=lambda item: (-item.score, item.start)):
        if any(window.start < other.end and window.end > other.start for other in selected):
            continue
        selected.append(window)
        if len(selected) >= limit:
            break
    return selected


def calculate_harmony(
    members: list[MemberInput],
    time_min: datetime,
    time_max: datetime,
) -> list[ScoredWindow]:
    start = _round_up(_as_utc(time_min), SLOT_MINUTES)
    end_limit = _as_utc(time_max)
    windows: list[ScoredWindow] = []
    while start + timedelta(minutes=WINDOW_MINUTES) <= end_limit:
        end = start + timedelta(minutes=WINDOW_MINUTES)
        scored = _score_window(members, start, end)
        if scored.available_members == scored.total_members and not any(
            _sleeping(
                start,
                member.user.current_timezone,
                member.user.sleep_start_minutes,
                member.user.sleep_end_minutes,
            )
            for member in members
        ):
            windows.append(scored)
        start += timedelta(minutes=SLOT_MINUTES)
    return _deduplicate(windows)


def collect_member_inputs(
    users: list[User],
    time_min: datetime,
    time_max: datetime,
) -> tuple[list[MemberInput], list[str]]:
    members: list[MemberInput] = []
    unknown: list[str] = []
    for user in users:
        connection: GoogleCalendarConnection | None = user.google_calendar_connection
        if not connection_is_usable(connection):
            unknown.append(user.name)
            continue
        try:
            intervals = fetch_free_busy(connection, _as_utc(time_min), _as_utc(time_max))
        except GoogleCalendarAuthorizationError:
            unknown.append(user.name)
            continue
        members.append(
            MemberInput(
                user=user,
                busy_intervals=tuple((_as_utc(item['start']), _as_utc(item['end'])) for item in intervals),
            )
        )
    return members, unknown
