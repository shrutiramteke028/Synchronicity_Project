# Feature 15 — Children, Routines, Reports, and Family Reminders

Feature 15 extends the existing Steps 1–14 project. Child profiles are managed by approved family members and are not accounts or family members. The updates are additive; existing family, user, calendar, call, location, and notification data are not reset or dropped.

## What the feature does

All approved members of a family can view and manage child profiles and recurring weekly routines, apply one-day schedule changes, update daily activity statuses, view reports, and submit or review incidents. Child, schedule, and incident queries are restricted to the signed-in member’s approved family. Children do not receive logins.

A recurring routine generates a date-specific activity when that day’s schedule is requested. A one-day edit is stored separately from the recurring routine. New activities begin as **Not Reported**. The only selectable statuses are **Completed**, **Partially Completed**, and **Not Completed**. No duration or study-hour tracking is used.

Weekly periods are Sunday through Saturday. A worker in the existing application process saves an immutable, per-child report at or after Saturday 11:55 PM in the family’s configured IANA timezone. A saved report includes schedule and status counts, completion and reporting percentages, daily and activity breakdowns, and its generation time. A corrected status affects live progress but does not silently rewrite a saved historical report. Duplicate reports for a child and week are prevented, and missed report runs are recovered when the worker resumes.

The worker sends one logical daily routine reminder at or after 10:00 PM family-local time. It uses the existing **Family updates and special-day reminders** preference. Approved members who turn that preference off are not sent that reminder.

A short predefined calendar of Indian national events and festivals uses the same notification history and delivery service. Notices are sent the day before, at or after 9:00 AM in the family timezone, to members whose family-update notifications are enabled. Fixed national dates recur annually. Movable festival dates are curated by year. The current dated festival entries cover 2027; add and verify the next year’s movable dates before that calendar year begins. Some traditions and regions observe on different dates, which is noted in the reminder and below. No event-management screen or third-party calendar service is required.

Emergency reports are saved before notification dispatch. The report response confirms the saved incident details. Other approved family members are notified; the reporter is excluded. Push delivery failures are retained in notification history and retried by the worker. Incident history shows the child, category, description, reporter, and date/time.

## Timezone setup

Existing families receive `UTC` as a migration-safe default. Update each family to its correct IANA timezone after applying migrations. An approved member can use the authenticated route:

```http
PATCH /family/timezone
Authorization: Bearer <JWT>
Content-Type: application/json

{"timezone":"Asia/Kolkata"}
```

Use a valid IANA name such as `Asia/Kolkata` or `America/Los_Angeles`. The schedule worker is part of the FastAPI application process, so at least one application process must remain running for automatic reminders and reports. It checks every 30 seconds; delivery may be a few seconds after the target time. FCM delivery also requires a valid device registration, configured service credentials, and device/browser permission.

## Configure and run on Windows

Copy the safe template and set local development values. Never commit a real `.env` file or service-account key.

```powershell
Copy-Item .\backend\.env.example .\backend\.env
# Edit backend\.env and set DATABASE_URL and a strong JWT_SECRET.

cd .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

In a second PowerShell window, from the project root:

```powershell
flutter pub get
flutter analyze
flutter test
flutter run -d chrome --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

For Android emulator use `http://10.0.2.2:8000`. For a physical device, use the development computer’s reachable LAN address. Configure Firebase web/mobile values and credentials separately to test real push delivery. The `.env.example` contains placeholders only.

## Database changes

The additive Alembic chain resolves to `0015_child_schedule_overrides`. It includes the restored no-op `0013_detected_timezone` history entry, followed by the child-feature, report/reminder, and date-specific override migrations. The festival calendar is application data and adds no database table or destructive migration. Apply forward migrations only:

```powershell
cd .\backend
alembic upgrade head
```

Do not downgrade, reset, drop, or truncate an existing database. Test the migration against a non-production copy first. The actual PostgreSQL upgrade could not be run in this sandbox because no PostgreSQL connection was available.

## Verification and limitations

Backend tests use in-memory SQLite and mocked push delivery. They verify family isolation and member permissions, recurrence and temporary overrides, status rules, report calculations and recovery, incident persistence/recipient targeting, notification preference handling, festival date selection, family-local event timing, and duplicate suppression. The current full backend test result and other checks are recorded in [`FEATURE15_FINAL_CORRECTIONS_REPORT.md`](FEATURE15_FINAL_CORRECTIONS_REPORT.md).

Flutter formatting, analysis, and tests require the Flutter/Dart SDK, which was unavailable in the implementation environment. Live PostgreSQL migration and real push delivery also remain unverified. The curated movable festival list currently includes common India dates for 2027 only; date differences by regional calendar or tradition are included where known. Update that list annually using a reliable India-specific calendar before adding another year.
