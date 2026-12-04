# Synchronicity FastAPI Backend

The backend uses FastAPI, SQLAlchemy, Alembic, and PostgreSQL. It preserves the existing Steps 1–6 authentication, family, invitation, join-request, approval, member-management, timezone, and availability APIs.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Configure `DATABASE_URL`, `JWT_SECRET`, and the optional Google Calendar variables in a local `.env` file. See `../STEP_7_GOOGLE_CALENDAR_SETUP.md` and `.env.example`. Do not commit that file.

The existing database target is `synchronicity_dev`. Step 7 uses one incremental migration, `0004_google_calendar`; it does not reset or recreate the database.

## Step 7 Google Calendar APIs

- `GET /calendar/status` — current authenticated user's connection state
- `POST /calendar/connect` — returns a signed Google OAuth authorization URL
- `GET /calendar/callback` — validates OAuth state and stores an encrypted refresh token
- `POST /calendar/disconnect` — disconnects only the authenticated user's calendar
- `GET /calendar/free-busy` — returns only the authenticated user's busy intervals
- `GET /calendar/family-common-availability` — returns common free intervals only when every family member has a usable calendar/manual state
- `GET /calendar/emergency` — reads the persisted Synchronicity emergency override
- `PATCH /calendar/emergency` — updates the authenticated user's emergency override

Google Calendar is optional. A disconnected user remains fully functional and uses manual availability. A disconnected calendar is represented as unknown/unavailable, never silently as free. The only requested Google scope is `https://www.googleapis.com/auth/calendar.freebusy`; the app does not create or modify events. Refresh tokens are encrypted on the backend and never returned to Flutter.

Connection status is user-scoped through `GoogleCalendarConnection.user_id`; the connection table primary key is never used as a user identifier. Existing rows are updated in place, preventing duplicate connections. The callback validates the signed state user before persistence. The family common-availability endpoint excludes Google busy intervals, manual BUSY members, and Emergency Busy members. If any member has no usable calendar connection, it returns `complete: false` instead of claiming that a slot is free.

## Step 6 APIs

- `GET /availability/me` — authenticated user's persisted home/current IANA timezone, availability, and timezone setup completion state
- `PATCH /availability/me` — update the authenticated user's own timezone and/or availability
- `PUT /availability/me` — equivalent update method
- `GET /family/members` — shared family member list for any authenticated family member, including role, current timezone, and availability

Availability is one of `AVAILABLE`, `MAYBE`, or `BUSY`. Timezones must be valid IANA identifiers such as `Asia/Kolkata`, `Africa/Nairobi`, or `Europe/London`.

## Existing Step 5 APIs

- `GET /family/me`
- `POST /family`
- `GET /family/invitations/me`
- `GET /family/invitations/{code}`
- `POST /family/join-requests`
- `GET /family/join-request/me`
- `GET /family/join-requests` — admin-only pending requests
- `POST /family/join-requests/{request_id}/accept`
- `POST /family/join-requests/{request_id}/reject`
- `DELETE /family/members/{user_id}` — admin-only removal of a normal member

## Database migration

Step 6 adds `users.availability` and the `availabilitystatus` enum using Alembic migration `0002_add_user_availability`. The repair adds `users.timezone_setup_completed` using migration `0003_tz_setup_completed`. Step 7 adds `users.emergency_busy` and the per-user `google_calendar_connections` table using migration `0004_google_calendar`. Existing users receive safe false defaults; no existing family or membership data is deleted or reset. Completion is set to `true` only after a successful timezone update.
