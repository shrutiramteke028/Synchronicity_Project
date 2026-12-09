# Synchronicity Flutter

Synchronicity is a mobile-first family coordination application migrated from the previous Expo/React Native implementation to Flutter/Dart.

## Phase 1

This project contains the Flutter user interface and navigation flow for welcome, password authentication, family creation and invitation links, join requests, pending approval, admin requests, timezone setup, dashboard, Harmony explanation, shared settings, and pre-call.

Backend authentication, Google Calendar, deep-link handling, ML/Harmony services, push notifications, and LiveKit Cloud family calling are implemented in the Phase 2 steps described below. Step 14 adds authenticated foreground live-location sharing.

## Run

```sh
flutter pub get
flutter analyze
flutter run
```

The application UI is implemented exclusively with Flutter widgets and Dart files under `lib/`.

## Phase 2 Step 9: Real-Time Availability

The backend provides an authenticated family-scoped WebSocket at `/ws/family?token=<JWT>`. The Flutter dashboard connects automatically, applies availability and Emergency Busy changes immediately, refreshes Harmony recommendations, and reconnects after an unexpected disconnect. See [`STEP_9_REALTIME_SETUP.md`](STEP_9_REALTIME_SETUP.md) for architecture, commands, event format, and the two-member manual test procedure.

## Phase 2 Step 10: AI Availability Predictions

This copy adds family-scoped historical availability observations, a conservative historical-pattern prediction model, cold-start handling, prediction APIs, and a dashboard prediction card. Existing Harmony scoring remains separate and authoritative. See [`STEP_10_AI_PREDICTIONS_SETUP.md`](STEP_10_AI_PREDICTIONS_SETUP.md) for migration, evaluation, API, and local run instructions.

## Phase 2 Step 11: Firebase notifications and deep links

Step 11 adds optional Firebase Cloud Messaging alongside the existing WebSocket updates, authenticated device registration, server-backed notification preferences, family-scoped notification history, validated `synchronicity://` deep links, and a notification settings screen. See [`STEP11_SETUP_GUIDE.md`](STEP11_SETUP_GUIDE.md) and [`STEP11_TEST_REPORT.md`](STEP11_TEST_REPORT.md) for configuration and validation details.

## Phase 2 Step 12: Reliability, notifications, and family scheduling

Step 12 adds persisted notification read state, authenticated notification navigation, FCM logout cleanup, resilient WebSocket recovery, persisted Harmony recommendations, family scheduling proposals and responses, authoritative confirmation revalidation, scheduling notifications, and structured preferred-time feedback. Google Calendar remains read-only. See [`STEP12_SETUP_GUIDE.md`](STEP12_SETUP_GUIDE.md) for migrations, API workflow, launch instructions, and validation evidence.

## LiveKit family video calling

Family calls use the official `livekit_client` Flutter SDK. FastAPI keeps LiveKit credentials server-side and issues short-lived room-scoped participant tokens. The existing family-call and participant tables remain authoritative for authorization and end-of-call lifecycle. See [`LIVEKIT_CALL_SETUP.md`](LIVEKIT_CALL_SETUP.md) for configuration, API behavior, and the two-account test procedure.

## Phase 2 Step 14: Live location sharing

Step 14 adds opt-in foreground GPS sharing, an interactive Flutter Map/OpenStreetMap family map, latest-location persistence, stale-coordinate protection, authenticated family-scoped location endpoints, location events on the existing family WebSocket, and optional start/stop notifications controlled by notification preferences. It does not add background tracking or location history. See [`STEP14_LIVE_LOCATION_SETUP.md`](STEP14_LIVE_LOCATION_SETUP.md) for setup, migration, privacy behavior, and manual testing.

## Feature 15: Children’s daily routines

Feature 15 adds family-owned child profiles, routines manageable by every approved family member, daily status updates and date-only schedule overrides, immutable weekly progress reports, and family-scoped incident reporting. The existing application worker sends timezone-aware daily reminders and event-day Indian festival greetings through the existing notification service. See [`FEATURE_15_CHILDREN_ROUTINES_SETUP.md`](FEATURE_15_CHILDREN_ROUTINES_SETUP.md) for child-routine behavior and [`INDIAN_FESTIVALS_FEATURE_REPORT.md`](INDIAN_FESTIVALS_FEATURE_REPORT.md) for the event-date, API, scheduler, migration, and validation details.

## Feature 15 final corrections

This archive includes the Feature 15 permission, routine-planning, scheduling, report-history, daily reminder, festival greeting, and emergency-report corrections, plus a user-facing wording review. See [`FEATURE15_FINAL_CORRECTIONS_REPORT.md`](FEATURE15_FINAL_CORRECTIONS_REPORT.md) for the child-routine corrections. For the latest festival behavior and validation status, see [`INDIAN_FESTIVALS_FEATURE_REPORT.md`](INDIAN_FESTIVALS_FEATURE_REPORT.md) and [`INDIAN_FESTIVALS_DATE_NOTES.md`](INDIAN_FESTIVALS_DATE_NOTES.md).

Apply the new migrations with `cd backend && alembic upgrade head` after configuring the existing database URL. Update each family's IANA timezone using the authenticated `PATCH /family/timezone` API; existing families receive a safe `UTC` default.
