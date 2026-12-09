# Step 14 – Live Location Sharing

Step 14 extends the existing Synchronicity Steps 1–13 project. It adds voluntary, authenticated, family-scoped foreground location sharing without replacing authentication, Firebase notifications, the existing family WebSocket, Google Calendar, or LiveKit calling.

## What is included

Each approved family member can open **Settings → Live Family Location**, choose **Start sharing**, and grant browser/device location permission. While sharing is enabled and the app is active, the Flutter client obtains the current device position approximately every 15 seconds and sends an update only when the device has moved at least 25 metres, except for the first update. Selecting **Stop sharing** cancels the foreground update timer, clears stored coordinates, and broadcasts removal of the member marker.

The backend stores only the latest location per user. It does not create location history. Location rows are keyed to both user and family, and every REST operation uses the existing JWT and the canonical approved-family membership check. Family viewers receive only active shares in their own family. A location older than `LOCATION_STALE_AFTER_SECONDS` is marked stale and its coordinates are omitted from the family response.

The existing `/ws/family?token=<JWT>` socket now also carries `location.sharing_started`, `location.updated`, and `location.sharing_stopped` events. Availability events, heartbeat, reconnect, event IDs, and family isolation are unchanged. Foreground coordinates are never sent through FCM; FCM is used only for optional start/stop notifications controlled by the `location_sharing_updates` preference.

## Migration and configuration

The existing additive migrations are preserved. Step 14 uses the existing family-call schema and does not require a new database migration for LiveKit:

```text
existing family-call migration -> 0012_live_location_sharing
```

Run it from the backend directory:

```sh
alembic upgrade head
alembic current
```

The expected current revision is `0012_live_location_sharing`. No downgrade, reset, drop, truncate, or manual database modification is required.

The backend template includes:

```env
LOCATION_STALE_AFTER_SECONDS=120
```

The default is 120 seconds. This controls when a sharing member’s coordinate is treated as stale; it does not silently stop the user’s sharing state.

## Backend endpoints

All endpoints require the existing `Authorization: Bearer <JWT>` header and an approved family membership.

```text
POST /location-sharing/start
POST /location-sharing/stop
POST /location-sharing/update
GET  /location-sharing/status
GET  /location-sharing/family
```

`POST /location-sharing/update` accepts latitude from -90 to 90 and longitude from -180 to 180. Updates are rejected unless the authenticated user has explicitly started sharing. Coordinates are cleared as soon as sharing stops.

## Run locally

Backend:

```sh
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Flutter Web in Chrome:

```sh
flutter pub get
flutter run -d chrome --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

The implementation adds `geolocator`, `flutter_map`, and `latlong2`. `flutter pub get` must be run on a machine with Flutter because the sandbox used for this delivery does not contain the Flutter SDK.

## Chrome and map requirements

Chrome permits geolocation on `localhost` and requires a secure HTTPS context for deployed sites. The user must approve the browser permission after pressing **Start sharing**. If permission is denied, location services are disabled, the browser cannot obtain a fix, or the API is unavailable, the screen presents an actionable error and does not continue sending positions.

The map uses the HTTPS OpenStreetMap tile URL and displays visible attribution. It requests only tiles needed for the interactive viewport. OpenStreetMap tiles are community-funded and best-effort; production deployments should monitor usage and move to an appropriate OSM-derived provider or self-hosted tile service if traffic grows. See the official policy: https://operations.osmfoundation.org/policies/tiles/

## Manual two-account test

1. Apply `alembic upgrade head` to a development PostgreSQL database.
2. Start FastAPI and Flutter Web in Chrome.
3. Log in as two approved members of the same family in separate Chrome profiles.
4. Open **Settings → Live Family Location** in both profiles.
5. In account A, press **Start sharing** and approve Chrome geolocation.
6. Confirm account A’s first marker appears in account B’s map after the first GPS update.
7. Move the device or use a permitted browser location test source and confirm the marker and **Updated** timestamp change without refreshing.
8. Confirm account B sees the sharing member in the family list and can tap the marker for details.
9. In account A, press **Stop sharing**. Confirm account B’s marker and active location entry disappear.
10. In a different family account, confirm `GET /location-sharing/family` does not expose account A’s location.
11. Deny permission in a third account and confirm no location update is sent.
12. Disable the location-sharing notification preference and verify start/stop does not create a delivered FCM notification for that account.

## Validation completed in the sandbox

The backend test suite passed:

```text
86 passed, 170 warnings
```

The new tests cover start, update, stop, coordinate clearing, family isolation, invalid coordinates, update-before-start rejection, and WebSocket event publication. Python compilation also passed.

Flutter analysis, Flutter tests, Chrome geolocation, browser permission prompts, real GPS, map tile rendering, and a two-account live WebSocket/media test could not be executed because Flutter/Dart and Chrome are unavailable in the sandbox. The native Android manifest includes foreground location permissions, but native runtime validation remains to be performed on a device.

## Privacy and limitations

This phase intentionally implements foreground sharing only. There is no background tracking, no location history, no public location URL, no client-supplied family scope, and no coordinates in application logs. The current WebSocket manager remains process-local like the existing Step 9 implementation; multi-worker deployments require a shared pub/sub layer for cross-process realtime delivery. The browser WebSocket continues to use the existing JWT query-parameter mechanism and should be replaced with a short-lived WebSocket ticket before production deployment if access-log exposure is a concern.
