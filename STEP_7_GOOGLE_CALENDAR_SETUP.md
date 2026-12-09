# Phase 2 Step 7 — Google Calendar Setup

Step 7 adds optional, per-user Google Calendar free/busy integration. Google Calendar is an input to Synchronicity, not a replacement for family membership, timezone, or manual availability.

## What Manus implemented

- Backend-managed Google OAuth authorization-code flow
- Narrow scope: `https://www.googleapis.com/auth/calendar.freebusy`
- Per-user encrypted refresh-token storage
- Optional connection status
- Free/busy retrieval for the authenticated user only
- Backend common-availability calculation that excludes Google busy intervals
- Refresh and disconnect controls in the existing Settings area
- Manual availability fallback when Google Calendar is not connected
- Persisted Synchronicity emergency Busy override
- Shared dashboard display of calendar-connected/manual status and emergency priority

Google Calendar events are never created, edited, deleted, or exposed by the app. Only busy intervals are used.

## Developer setup — Google Cloud

1. Create or select a Google Cloud project.
2. Enable the **Google Calendar API**.
3. Configure **Google Auth Platform / OAuth consent screen**.
4. Choose **External** or **Internal** according to the development organization.
5. Add developer test users when the consent screen is in testing mode.
6. Request only this scope:

   ```text
   https://www.googleapis.com/auth/calendar.freebusy
   ```

7. Create a Web application OAuth client credential.
8. Add the exact redirect URI:

   ```text
   http://localhost:8000/calendar/callback
   ```

   For another backend host, use that exact HTTPS callback URL instead.
9. Copy the client ID and secret into a local backend `.env` file based on `backend/.env.example`.
10. Generate a Fernet encryption key:

    ```bash
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    ```

11. Never commit `.env`, client secrets, refresh tokens, credential JSON files, or private keys.
12. Google verification and production release configuration are still required before claiming production readiness.

## Backend configuration

From `backend/.env.example`, set local values:

```dotenv
DATABASE_URL=postgresql+psycopg2://localhost/synchronicity_dev
JWT_SECRET=use-a-long-random-secret
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
GOOGLE_REDIRECT_URI=http://localhost:8000/calendar/callback
GOOGLE_SUCCESS_REDIRECT_URI=http://localhost:8080/calendar-connected
GOOGLE_TOKEN_ENCRYPTION_KEY=...
```

The existing `synchronicity_dev` database remains the database target. Apply incremental migrations only:

```bash
cd backend
alembic upgrade head
```

Step 7 adds migration `0004_google_calendar`, which creates the per-user connection table and persisted `users.emergency_busy` flag. It does not reset existing data.

## API endpoints

All endpoints except the OAuth callback require the existing Synchronicity JWT.

```text
GET   /calendar/status
POST  /calendar/connect
GET   /calendar/callback
POST  /calendar/disconnect
GET   /calendar/free-busy
GET   /calendar/emergency
PATCH /calendar/emergency
```

### Connection flow

1. Flutter calls `POST /calendar/connect`.
2. FastAPI returns a signed, short-lived Google authorization URL.
3. Flutter opens the URL externally.
4. The user selects their own Google account and accepts or declines.
5. Google redirects to `/calendar/callback`.
6. FastAPI validates signed state, exchanges the code, encrypts the refresh token, and stores it for that Synchronicity user.
7. Flutter can refresh `/calendar/status`.

A denied or cancelled authorization leaves the user disconnected and does not block Synchronicity.

### Free/busy behavior

`GET /calendar/free-busy` returns only busy intervals for the authenticated user's primary calendar and requested window. Event titles, descriptions, attendees, and private details are not stored or returned.

When the user is not connected, the response explicitly reports:

```json
{
  "connected": false,
  "busy_intervals": [],
  "unavailable_reason": "Google Calendar is not connected; manual availability remains active."
}
```

Not connected is **UNKNOWN**, not FREE.

`GET /calendar/family-common-availability` combines all family members’ current state. It excludes Google busy intervals, manual BUSY members, and Emergency Busy members. If any member has no usable calendar connection, the response is incomplete and contains no free intervals; an unknown calendar is never presented as available.

## Optional connection behavior

A user without Google Calendar can still:

- Log in
- Join and remain in a family
- Complete timezone setup
- Use the shared dashboard
- Set manual availability
- Use Emergency Busy
- Participate in family coordination

The dashboard distinguishes `Calendar connected` from `Manual availability` using backend data.

## Emergency override

Emergency Busy is a Synchronicity-level persisted override. It does not create or change a Google Calendar event.

Effective priority:

```text
Emergency Busy > Google Calendar busy > Manual availability
```

Turning the override off returns the user to normal calendar/manual behavior.

## Local testing

Start PostgreSQL with the existing `synchronicity_dev` database, then:

```bash
cd backend
python -m pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Run backend tests:

```bash
PYTHONPATH=. pytest -q
```

For Flutter:

```bash
flutter pub get
flutter analyze
flutter test
```

### Two-account scenario

1. Use two existing Synchronicity users in the same `family_members` family.
2. Connect Google Calendar for user A.
3. Leave Google Calendar disconnected for user B.
4. Confirm user A reports `connected: true` and receives free/busy intervals.
5. Confirm user B reports `connected: false` and can still use manual availability.
6. Enable Emergency Busy for user B.
7. Confirm the backend persists `emergency_busy: true` and the dashboard shows emergency priority.
8. Disable Emergency Busy and confirm normal manual/calendar behavior returns.
9. Disconnect user A and confirm only user A's connection is removed.

After returning from the external Google authorization page, return to the app. Settings listens for the Flutter app-resumed lifecycle event and refreshes `/calendar/status`, so the connected state updates without a hard refresh.

## Security notes

- OAuth client credentials come only from backend environment variables.
- Refresh tokens are encrypted with Fernet before database storage.
- Refresh tokens are never returned to Flutter.
- OAuth state is signed, short-lived, and bound to the Synchronicity user ID.
- Calendar endpoints use the existing authenticated JWT identity.
- A user cannot read another user's connection or free/busy data.
- No calendar credential or real secret belongs in this ZIP.

## Not implemented in Step 7

Step 7 does not implement:

- Harmony Engine
- ML prediction
- GPS or automatic timezone detection
- WebSockets
- Push notifications
- Family calling
- Automatic family call scheduling
- Calendar event creation or modification
- A generic calendar UI
- Google production verification or release approval
