# Step 11 FCM audit and corrective report

## Root causes identified

The delivered Step 11 ZIP had browser service-worker files, but the Flutter Firebase plugin was initialized with `Firebase.initializeApp()` and no `lib/firebase_options.dart` or explicit Web `FirebaseOptions`. The `web/firebase-config.js` file was therefore not used by Flutter's `firebase_messaging` plugin. On Chrome, initialization could fail before token retrieval and the `onMessage` listener were established.

The backend also suppressed a repeated event state whenever the latest history row had the same `entity_id`, even when the prior Firebase send had failed. That could permanently block a valid retry. Firebase errors were reduced to an exception type, making project mismatch and token rejection difficult to diagnose safely.

## Corrective changes

- Added `lib/firebase_options.dart`, using `--dart-define` values for Web `apiKey` and `appId`; no project-specific credentials are committed.
- Updated `lib/services/notification_service.dart` to initialize Web Firebase with those explicit options while retaining native platform initialization.
- Preserved post-authenticated token registration and Web VAPID support.
- Updated `backend/app/services/notification_service.py` to validate the configured Firebase project, log safe Firebase error codes and bounded redacted details, and permit retry when the latest same-state notification was not delivered.
- Added `FIREBASE_PROJECT_ID` to backend configuration with the existing project as the default.
- Added tests for cross-account token claiming and retry after failed delivery.
- Preserved family recipient selection, self-notification exclusion, preferences, WebSockets, history, deep links, migrations, and the existing UI.

## Configuration for the existing project

The frontend requires the Firebase Web app values from the existing `synchronicity-app-0505` project:

```powershell
flutter run -d chrome `
  --dart-define=API_BASE_URL=http://127.0.0.1:8000 `
  --dart-define=FCM_WEB_API_KEY=YOUR_WEB_API_KEY `
  --dart-define=FCM_WEB_APP_ID=YOUR_WEB_APP_ID `
  --dart-define=FCM_WEB_VAPID_KEY=YOUR_PUBLIC_VAPID_KEY
```

Replace the placeholders in `web/firebase-config.js` locally with the same Web app values. The service worker cannot read Dart compile-time defines, so it needs the matching non-secret Web config in that file. The backend needs the locally stored service-account path and optional project ID:

```text
FIREBASE_SERVICE_ACCOUNT_PATH=C:\path\to\firebase-service-account.json
FIREBASE_PROJECT_ID=synchronicity-app-0505
```

Do not commit or place the service-account JSON in the ZIP.

## Test results

| Test | Result | Evidence |
|---|---|---|
| Backend full suite | PASS | `75 passed, 128 warnings` |
| Backend Python compilation | PASS | `python -m compileall -q app` |
| Token ownership protection | PASS | New backend regression test; cross-account reuse returns HTTP 409 |
| Failed-delivery retry | PASS | New backend regression test; undelivered same-state history can retry |
| Member 1/Member 2 real device registration | NOT TESTED | Requires the user's Firebase Web config and browser profiles |
| Member-to-member real FCM delivery | NOT TESTED | No browser or live Firebase credentials in this environment |
| Foreground Chrome display | NOT TESTED | Flutter/Dart unavailable in this environment |
| Background Chrome display | NOT TESTED | Requires Chrome service-worker execution |
| Flutter analyze/test | NOT TESTED | Flutter/Dart unavailable in this environment |

A successful backend Firebase `messaging.send()` response is not treated as proof of browser display.

## Database and preservation

No database was reset, dropped, migrated, or included. The existing migration chain is preserved. The original delivered Step 11 ZIP was not overwritten during implementation; the corrected ZIP is a separate package with the requested standard filename.
