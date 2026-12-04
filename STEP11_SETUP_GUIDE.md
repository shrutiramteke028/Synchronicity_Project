# Phase 2 Step 11 Setup Guide

Step 11 adds Firebase Cloud Messaging alongside the existing Step 9 WebSocket channel. WebSockets continue to update a connected dashboard; FCM is used for background and terminated-app notifications.

## Backend

Install dependencies and migrate the existing Step 10 database without resetting it:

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

Set `FIREBASE_SERVICE_ACCOUNT_PATH` to the local path of a Firebase Admin SDK service-account JSON file. Never commit that JSON file. If the setting is empty or invalid, the API continues to start and automated tests remain runnable; notification history is still recorded and delivery is skipped safely.

## Firebase Console and Android

1. Create or select a Firebase project.
2. Enable Cloud Messaging.
3. Register the Android application using the package ID in `android/app/build.gradle.kts`.
4. Download `google-services.json` from Firebase and place it at `android/app/google-services.json` locally. It is intentionally excluded from the ZIP.
5. Confirm Android notification permission is enabled for Android 13+; the project includes `POST_NOTIFICATIONS` and requests permission at runtime.
6. Run `flutter pub get` and `flutter run` on a configured Android device.

The final runtime push test requires real Firebase credentials, a registered device, and a physical or emulator device with Google Play services. It was not performed in this environment.

## Notification API

All endpoints require the existing JWT:

```text
POST   /notifications/register-device
DELETE /notifications/unregister-device
GET    /notifications/preferences
PATCH  /notifications/preferences
GET    /notifications/history
```

Device tokens are accepted only for the authenticated user and are never included in API responses. Duplicate tokens update their existing registration. Preferences default to availability, Emergency Busy, invitations, and membership updates enabled; AI prediction suggestions are disabled by default.

## Event behavior

- Manual availability transitions notify other members in the same family only.
- Timezone-only, sleep-only, and repeated identical availability writes do not notify.
- Emergency Busy transitions notify other family members and do not alter manual availability.
- Join requests, approvals, and member removal use the membership preference and family scope.
- AI predictions remain advisory and do not generate push notifications on every refresh.
- Firebase delivery failure does not fail the originating application operation.

Notification history is user-scoped. Event/entity identifiers provide best-effort duplicate suppression.

## Deep links

Notification payloads use validated custom-scheme links such as:

```text
synchronicity://family/42/availability
synchronicity://family/42/members
synchronicity://invitation/<invitation-code>
```

The Flutter parser rejects unsupported schemes, malformed family IDs, and empty/oversized invitation codes. The Android manifest declares the `synchronicity` scheme. Navigation enters a protected Flutter destination; backend authorization remains authoritative.

Firebase Dynamic Links is not used because it has been discontinued.

## Manual end-to-end checks

1. Sign in as two members, register each device, and confirm only the authenticated user owns each token in PostgreSQL.
2. Disable availability notifications for Member B, change Member A availability, and verify no push is sent to B; re-enable and repeat.
3. Toggle Emergency Busy ON and OFF and verify other family devices receive each enabled event.
4. Use two families and verify events from Family A do not appear in Family B history or delivery.
5. Put the Android app in background and then terminated state, trigger an event, tap the notification, and verify the validated destination opens.
6. Validate expired or unauthorized invitations through the existing backend flow rather than trusting notification payloads.
