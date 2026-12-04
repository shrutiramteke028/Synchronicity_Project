# Step 11 Test Report

## Backend

The backend suite includes the inherited Step 1–10 tests plus Step 11 notification tests for:

- Authenticated and unauthenticated device registration.
- Duplicate token updates.
- Secure unregistration ownership.
- Preference defaults, updates, and isolation.
- Availability notification generation and self-notification prevention.
- Emergency Busy notification generation.
- Family-scoped delivery and cross-family isolation.
- Existing historical availability and AI prediction behavior.

Firebase delivery is mocked or safely disabled when credentials are unavailable. No real Firebase credentials are required for backend tests.

Run:

```bash
cd backend
pytest -v
```

## Flutter

The project includes `test/notification_service_test.dart` for:

- Family availability deep-link parsing.
- Invitation deep-link parsing.
- Invalid/unsupported payload rejection.

Run locally after installing Flutter and fetching packages:

```bash
flutter pub get
flutter analyze
flutter test
```

Flutter/Dart were not installed in the implementation environment, so Flutter analysis and tests were not executed here and are not claimed as passed.

## Real Firebase

Real FCM delivery, background delivery, terminated-app launch, Android permission prompts, and Firebase Console configuration require a locally configured Firebase project and device. Those manual tests remain pending configuration.
