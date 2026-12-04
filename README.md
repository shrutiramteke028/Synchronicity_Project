# Synchronicity Flutter

Synchronicity is a mobile-first family coordination application migrated from the previous Expo/React Native implementation to Flutter/Dart.

## Phase 1

This project contains the complete local/mock UI and navigation flow for welcome, password authentication, family creation and invitation links, join requests, pending approval, admin requests, timezone setup, dashboard, Harmony explanation, shared settings, and pre-call.

Backend authentication, Google Calendar, deep-link handling, location services, ML/Harmony services, push notifications, and Daily.co remain future integrations. The UI uses constructor-friendly models and replaceable service abstractions so those capabilities can be connected later.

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

Step 12 adds persisted notification read state, authenticated notification navigation, FCM logout cleanup, resilient WebSocket recovery, persisted Harmony recommendations, family scheduling proposals and responses, authoritative confirmation revalidation, scheduling notifications, and structured preferred-time feedback. Google Calendar remains read-only and Daily.co video calling is not implemented. See [`STEP12_SETUP_GUIDE.md`](STEP12_SETUP_GUIDE.md) for migrations, API workflow, launch instructions, and validation evidence.

## Daily.co family video calling

The next phase adds authenticated family-scoped Daily.co calls. Flutter Web embeds Daily Prebuilt through the official `daily-js` browser SDK; FastAPI keeps the Daily API key server-side, creates private rooms and short-lived room-scoped meeting tokens, and sends call invitations through Firebase. See [`STEP13_DAILY_CALLS_SETUP.md`](STEP13_DAILY_CALLS_SETUP.md) for configuration, migrations, endpoints, and the two-account Chrome test procedure.
