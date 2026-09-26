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
