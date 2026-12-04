# Step 11 FCM corrective update

## Root cause found in the restored Step 11 implementation

The backend was sending a generic notification/data message, but the Flutter foreground handler immediately returned when `kIsWeb` was true. Therefore a browser that received a foreground FCM message could not display anything. The delivered Step 11 archive also did not contain the web service-worker files referenced by the manual debugging notes. A second reliability issue was that startup attempted device registration before login; the authentication error was caught and there was no guaranteed retry when the token itself did not refresh.

This update keeps WebSockets unchanged, displays foreground browser notifications through the browser Notification API, adds the Firebase Messaging service worker for background notifications, registers the device after authentication, and sends an explicit Web FCM notification payload. The backend now logs event, recipient/device count, Firebase message ID/error type, and history outcome without logging tokens or credentials.

## Firebase configuration

The ZIP contains `web/firebase-config.js` with non-secret placeholders. Replace `apiKey` and `appId` with the values from Firebase Console for web app project `synchronicity-app-0505`. In Firebase Console, Cloud Messaging > Web configuration, create or copy the Web Push certificate VAPID key.

Start the Flutter web app with the VAPID key supplied at compile time:

```powershell
flutter pub get
flutter run -d chrome --dart-define=API_BASE_URL=http://127.0.0.1:8000 --dart-define=FCM_WEB_VAPID_KEY=YOUR_PUBLIC_VAPID_KEY
```

Do not place the Firebase Admin service-account JSON in this project or ZIP. The backend reads it only from the local `FIREBASE_SERVICE_ACCOUNT_PATH` in `backend/.env`.

## Backend startup

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Set DATABASE_URL and FIREBASE_SERVICE_ACCOUNT_PATH locally.
alembic upgrade head
$env:PYTHONPATH = "."
uvicorn app.main:app --reload
```

The migration chain is unchanged and no database reset is required.

## Two-member browser test

1. Run the backend and Flutter web app over an origin that can register a service worker, normally `http://localhost` or HTTPS.
2. Open Chrome with two separate profiles. Sign in as Member 1 and Member 2, each in a separate profile.
3. Grant browser notification permission. Confirm both profiles request an FCM token and register a `web` device after authentication. Tokens are never printed by the app or returned by the API.
4. Confirm the backend logs a successful device registration for each authenticated account and verify ownership directly in PostgreSQL if needed.
5. With both apps open in the foreground, have Member 1 activate Emergency Busy. Member 2 should see the WebSocket update and a browser notification. Member 1 must not receive a self-notification.
6. Repeat with Member 1's browser in the background. The service worker should display the notification. Click it; the Flutter app receives the deep-link payload and routes through the existing validated notification destination.
7. Deactivate Emergency Busy and activate it again. Each actual transition should create one history row and delivery attempt; an identical repeated request should not create a duplicate.
8. Disable Member 2's Emergency Busy preference and repeat. The event must remain family-scoped but no delivery attempt should be made for Member 2.

## Validation performed in this environment

- Backend: `73 passed, 124 warnings` using a temporary environment, plus Python compilation passed.
- Flutter/Dart: not run because Flutter and Dart are unavailable in the Manus environment.
- Real Firebase/browser delivery: not run because this environment has no user Firebase Web configuration, VAPID key, browser session, or service-account credentials. Successful backend `messaging.send()` is not represented as proof of browser display.

No database was reset, modified, or included. No credentials, service-account JSON, access tokens, `.env`, build cache, virtual environment, or database file is included.
