import json
from datetime import date, datetime, timezone
from pathlib import Path

from app.services.festival_events import events_on, india_today

DATA_PATH = Path(__file__).resolve().parents[1] / 'data' / 'indian_festivals.json'


def test_dataset_records_have_unique_keys_and_required_fields():
    data = json.loads(DATA_PATH.read_text(encoding='utf-8'))
    assert data['reference_timezone'] == 'Asia/Kolkata'
    for year, records in data['years'].items():
        keys = [record['key'] for record in records]
        assert len(keys) == len(set(keys))
        for record in records:
            assert record['category']
            assert record['greeting']
            assert record['date_status'] in {'verified', 'pending_moon_sighting', 'unverified'}
            assert date.fromisoformat(record['date']).year == int(year)
            assert record['sources']


def test_verified_events_return_category_greeting_and_official_sources():
    event = next(item for item in events_on(date(2027, 3, 23)) if item.key == 'holi')
    assert event.category == 'Hindu'
    assert event.greeting
    assert event.date_status == 'verified'
    assert any('imd.gov.in' in source for source in event.sources)


def test_moon_sighting_dependent_dates_are_not_exposed_as_events():
    assert not any(item.key == 'eid_ul_fitr' for item in events_on(date(2027, 3, 10)))
    assert not any(item.key == 'eid_ul_adha' for item in events_on(date(2027, 5, 17)))


def test_missing_year_has_no_guessed_or_recurring_lunar_dates():
    assert events_on(date(2030, 3, 23)) == []


def test_common_examples_are_kept_in_the_annual_dataset():
    data = json.loads(DATA_PATH.read_text(encoding='utf-8'))
    keys = {record['key'] for record in data['years']['2027']}
    assert {
        'makar_sankranti', 'republic_day', 'maha_shivratri', 'holi',
        'ram_navami', 'mahavir_jayanti', 'eid_ul_fitr', 'independence_day',
        'raksha_bandhan', 'krishna_janmashtami', 'ganesh_chaturthi',
        'gandhi_jayanti', 'dussehra', 'diwali', 'bhai_dooj', 'christmas',
    } <= keys


def test_fixed_christmas_is_year_specific_and_india_day_is_used():
    assert [item.key for item in events_on(date(2026, 12, 25))] == ['christmas']
    assert events_on(date(2027, 12, 25))[0].day == date(2027, 12, 25)
    assert india_today(datetime(2027, 1, 13, 18, 30, tzinfo=timezone.utc)) == date(2027, 1, 14)
