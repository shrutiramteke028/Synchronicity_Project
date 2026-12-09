# Indian Festival Dataset Update Report

## What changed

The festival calendar now reads source-attributed annual records from `backend/data/indian_festivals.json` rather than Python-coded fixed/movable-date lists. Each event record contains its name, ISO date, category, greeting, verification state, and official source URLs. The IMD/PAC Rashtriya Panchang is documented as the primary date reference; DoPT annual holiday notices are used as secondary official confirmation. The Ministry of Home Affairs recurring-day list supports retained National Science Day, Children's Day, and Constitution Day entries.

The backend's existing India-date endpoint and FCM scheduler continue consuming the same `events_on()` function. It returns only records marked `verified`, so the existing Home banner and delivery ledger stay on the same date source and idempotent delivery path. 2027 Eid al-Fitr and Eid al-Adha remain `pending_moon_sighting` because DoPT says their dates may change after moon-sighting announcements. The records are not exposed to the banner or notification scheduler until authoritatively updated.

The endpoint now includes event category. The Flutter model reads that field and uses a compatibility fallback for older responses. No database migration, paid API, frontend calendar dashboard, or third-party date API was added. Annual updates require editing the JSON file and shipping it with the backend; no frontend code update is needed.

## Changed files

- `backend/data/indian_festivals.json` — annual event records for 2026–2027 with statuses, categories, greetings and source URLs.
- `backend/app/services/festival_events.py` — load the annual JSON and suppress pending/unverified records for both UI and scheduling.
- `backend/app/routers/family.py` — include event category in the existing `/family/indian-events/today` response.
- `lib/models/app_models.dart` — parse category while retaining compatibility with responses that omit it.
- `backend/tests/test_festival_events.py` — cover dataset integrity, fields, verified-only visibility, pending moon-sighting suppression, missing-year behavior, and India-date boundaries.
- `INDIAN_FESTIVALS_DATE_NOTES.md` — official source hierarchy and annual update instructions.
- `backend/README.md` — backend dataset/update behavior.
- `INDIAN_FESTIVALS_FEATURE_REPORT.md` — this updated implementation record.

## Validation

- Focused festival tests: **6 passed** (`pytest -q tests/test_festival_events.py`).
- JSON validation and Python bytecode compilation of changed backend sources: **passed**.
- Full backend suite: **not collected**. Collection fails in the existing `app/schemas/children.py` circular self-import (`cannot import name 'ChildCreate' from partially initialized module`). That unrelated module was not changed.
- Flutter `dart format`, `flutter analyze`, and Flutter tests: **not run** because Flutter and Dart executables are unavailable in this environment.
- FCM push delivery was not exercised against a live Firebase project/device; existing Firebase credentials and deployment are required.

## Scope and setup

No Alembic migration is required. Keep existing backend/Firebase configuration unchanged. For a new year, review the official IMD/PAC and DoPT sources, add a year object in `backend/data/indian_festivals.json`, and leave uncertain lunar or moon-sighting dates unverified until official confirmation. The backend reads the JSON at API/scheduler time.

This update addresses the festival-date source and dataset requirements. It does not implement the separate device-time-zone detection/synchronization items from the attached broader brief; existing timezone code was left untouched to avoid unrelated changes.
