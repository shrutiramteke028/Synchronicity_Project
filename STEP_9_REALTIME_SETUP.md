# Phase 2 Step 9: Real-Time Availability Updates

## Architecture

The FastAPI backend exposes an authenticated WebSocket endpoint:

```text
/ws/family?token=<JWT access token>
```

The JWT is decoded using the existing authentication settings. The backend then loads the authenticated user and their `family_members` membership before accepting the socket. Connections are stored by family ID in an in-memory connection manager, so events cannot cross family boundaries.

The existing REST mutation endpoints remain the source of truth:

- `PATCH /availability/me` and `PUT /availability/me`
- `PATCH /calendar/emergency`

After each successful database commit, the backend broadcasts an `availability.updated` event to the authenticated user’s family channel. The event contains the member ID, display name, current timezone, manual availability, Emergency Busy state, and saved sleep-minute values. No password, JWT, Google token, or calendar credentials are sent.

The Flutter dashboard connects after it loads, applies incoming events to the matching family member row, refreshes Harmony recommendations, and reconnects automatically with exponential backoff after a dropped connection.

## Run locally

Backend:

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Flutter:

```bash
flutter pub get
flutter analyze
flutter test
flutter run
```

The Flutter client uses `web_socket_channel`. The WebSocket URL is derived from `API_BASE_URL`; HTTP becomes WS and HTTPS becomes WSS. If no compile-time API base is supplied, the existing defaults remain `127.0.0.1:8000` for web and `10.0.2.2:8000` for Android emulators.

## Manual two-member test

1. Start the backend and Flutter app.
2. Create or use a family with two approved members.
3. Log in as Member A on one device/browser and Member B on another.
4. Open both family dashboards and confirm the dashboard shows `Live family updates connected`.
5. On Member A, change availability to `BUSY` and save.
6. Confirm Member B’s dashboard changes Member A’s row to `BUSY` without pressing Refresh.
7. Change Member A back to `AVAILABLE` and confirm the update arrives.
8. Toggle Emergency Busy for Member A and confirm Member B sees `EMERGENCY BUSY`; toggle it off and confirm the state returns.
9. Close Member B’s app/browser, change Member A’s state, reopen Member B, and confirm it reconnects and loads the current REST state.
10. Repeat with a user from a different family; that user must never receive the first family’s events.

## Event shape

```json
{
  "type": "availability.updated",
  "source": "availability",
  "member": {
    "user_id": 42,
    "name": "Member A",
    "current_timezone": "Asia/Kolkata",
    "availability": "BUSY",
    "emergency_busy": false,
    "sleep_start_minutes": 1380,
    "sleep_end_minutes": 420
  }
}
```

A successful connection first receives:

```json
{
  "type": "connection.ready",
  "family_id": 7,
  "user_id": 42
}
```

## Limitations

The connection manager is process-local memory. It supports multiple simultaneous connections and family isolation within one FastAPI process. A multi-worker or multi-instance production deployment would need a shared broker such as Redis pub/sub so an update received by one worker reaches sockets connected to other workers. No Redis dependency was introduced in Step 9.
