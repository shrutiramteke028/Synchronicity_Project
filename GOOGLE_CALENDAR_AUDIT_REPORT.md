# Google Calendar Integration Audit and Repair Report

## Root cause analysis

The Dashboard and Settings were not guaranteed to agree for two independent reasons.

First, the backend used `db.get(GoogleCalendarConnection, current.id)`. `db.get()` looks up the connection table primary key (`id`), not its `user_id` column. Because connection IDs and Synchronicity user IDs are unrelated, the lookup could return no row or the wrong row. The same primary-key mistake affected persistence and disconnect behavior.

Second, the Dashboard read status indirectly through `/family/members`, while Settings read `/calendar/status`. Settings also performed its initial request only when the screen was created. OAuth occurred in an external browser, and the app did not refresh status when it resumed. A temporary FreeBusy error could also prevent Settings from retaining the already-successful connected status.

The repair makes status user-scoped, uses one local decryptability check for both `/calendar/status` and family-member serialization, refreshes Settings on app resume, and preserves connected state when a later FreeBusy request fails.

## Backend changes

- `persist_connection()` now queries `GoogleCalendarConnection.user_id == user_id` and updates the existing row instead of creating duplicates.
- Existing refresh tokens are replaced in place and remain encrypted with Fernet.
- The OAuth callback validates that the signed-state user still exists before persistence.
- Optional provider account identifiers are preserved when returned by the token exchange.
- `/calendar/status`, `/calendar/free-busy`, and `/calendar/disconnect` use authenticated `user_id` lookup.
- Status is reported connected only when an encrypted refresh token is locally decryptable.
- `/family/members` uses the same status check as `/calendar/status`.
- Added `/calendar/family-common-availability`.
- The common-availability endpoint excludes Google busy intervals, manual BUSY members, and Emergency Busy members.
- If any family member has no usable calendar connection, the endpoint returns `complete: false` and no free intervals. Unknown is never treated as free.

## Flutter changes

- Dashboard refreshes `/calendar/status` using the authenticated session and stores the result in the shared session state.
- Settings listens for `AppLifecycleState.resumed` and refreshes after returning from the external OAuth browser.
- Settings retains and displays the connected state even if a later FreeBusy request fails.
- Settings displays the optional connected account identifier when provided by the backend.
- Added typed parsing for family common-availability results.
- Removed the stale hardcoded `40%` calendar-availability explanation value.

## Modified files

- `backend/app/services/google_calendar_service.py`
- `backend/app/routers/calendar.py`
- `backend/app/routers/family.py`
- `backend/app/schemas/calendar.py`
- `backend/tests/test_step7_calendar.py`
- `lib/models/app_models.dart`
- `lib/services/family_api_service.dart`
- `lib/services/phase_one_services.dart`
- `lib/screens/flow_screens.dart`
- `test/family_api_service_test.dart`
- `backend/README.md`
- `STEP_7_GOOGLE_CALENDAR_SETUP.md`
- `GOOGLE_CALENDAR_AUDIT_REPORT.md`

No database schema change was introduced by this audit repair. The existing Step 7 migration remains `0004_google_calendar`.

## Tests executed

Backend:

```text
43 passed, 70 warnings
```

The backend tests cover the existing Step 1–6 suite plus Step 7 OAuth persistence, duplicate prevention, user-scoped status, token encryption, FreeBusy handling, disconnect isolation, emergency override, and common-availability behavior.

Alembic validation was performed offline with:

```text
0004_google_calendar (head)
0001_initial_core_entities
→ 0002_add_user_availability
→ 0003_tz_setup_completed
→ 0004_google_calendar
```

`alembic upgrade head --sql` was used to render and inspect SQL only. No database connection or database mutation was performed in this audit.

Flutter validation could not be executed in the Manus environment because the Flutter SDK is not installed:

```text
flutter: command not found
```

Run locally:

```bash
flutter pub get
flutter analyze
flutter test
```

## Manual verification still required

A live Google OAuth and FreeBusy test requires the project owner’s Google Cloud OAuth credentials, configured redirect URI, consent-screen test user, and a real Google Calendar event. Those credentials were not available in this environment, so successful live Google authorization and access-token refresh are not claimed as executed.

Recommended two-account test:

1. Connect Google Calendar for one family member.
2. Leave the second member disconnected.
3. Confirm `/calendar/status` and Settings show the same state.
4. Return from OAuth and confirm Settings refreshes without a hard refresh.
5. Add a test Google Calendar event and verify it appears as a busy interval.
6. Confirm `/calendar/family-common-availability` does not include that interval.
7. Confirm a disconnected member produces `complete: false`, not a falsely free interval.
8. Disconnect one account and verify the other account remains connected.

## Database safety

- No database was dropped or recreated.
- No records were deleted.
- No tables were truncated.
- No credentials were changed.
- No migration was applied to the database.
- No database data is included in the project package.
