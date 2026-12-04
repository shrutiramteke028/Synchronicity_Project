# Synchronicity Phase 2 — Daily.co Family Calling

## Architecture

Flutter Web embeds the official Daily Prebuilt interface through the pinned `daily-js` browser bundle. The `daily_flutter` package was not selected because its current published platform metadata is Android/iOS, while this application must continue to work in Chrome.

FastAPI owns the Daily API key, creates private rooms, creates short-lived room-scoped meeting tokens, verifies family membership, persists calls and participants, and sends call invitations through the existing Firebase notification service. The Flutter client receives only a room URL and a short-lived meeting token.

Google Calendar remains read-only. Daily calls do not create or modify calendar events.

## Daily account configuration

1. Create or use a Daily account and create a Daily domain.
2. Create a Daily API key in the Daily developer dashboard.
3. Copy `backend/.env.example` to `backend/.env`.
4. Set these values in `backend/.env`:

```env
DAILY_API_KEY=your-server-side-daily-api-key
DAILY_DOMAIN=your-domain.daily.co
DAILY_TOKEN_EXPIRY_SECONDS=3600
```

Never place `DAILY_API_KEY` in Flutter code, Firebase configuration, browser JavaScript, or a committed file.

## Database and backend launch

Apply the additive migration without resetting existing data:

```sh
cd backend
alembic upgrade head
uvicorn app.main:app --reload
```

The new migration is `0011_daily_family_calls`, following `0010_proposal_preferred_time`. It creates `family_calls` and `family_call_participants`.

## Flutter Web launch

The project loads `@daily-co/daily-js@0.89.1` from the official unpkg CDN in `web/index.html`:

```sh
flutter pub get
flutter run -d chrome
```

A family member can start a call from Settings → Start Family Call or from the existing Family Call pre-call flow. Other family members receive an FCM invitation with a deep link such as `synchronicity://family/42/call/17`. The notification destination verifies the authenticated user’s family before opening the call.

## API endpoints

- `POST /calls/start` creates or reuses the authenticated family’s active private room and returns a user-specific meeting token.
- `POST /calls/{call_id}/join` verifies family membership and returns a room-scoped meeting token.
- `POST /calls/{call_id}/leave` records the participant departure and ends the persisted call when all tracked participants have left.
- `GET /calls/active` returns the current active call for the authenticated family, if any.
- `GET /calls/{call_id}` returns family-authorized call and participant metadata.

## Two-account test

1. Run the backend with valid Daily credentials and apply migrations.
2. Run the Flutter app in Chrome for two authenticated accounts belonging to the same family, using separate Chrome profiles or browsers.
3. From account A, open Settings → Start Family Call.
4. Confirm account B receives a Firebase notification titled “Family call started”.
5. Open the notification and confirm it reaches the call screen.
6. Verify both Daily Prebuilt interfaces show actual participant video/audio, participant names, camera and microphone controls, and connection status.
7. Leave from account A and confirm account B remains in the call.
8. Leave from account B and confirm the call ends in the backend.
9. Attempt to open the call deep link from an account in another family; the backend must return a family-call-not-found response and the Flutter router must not join the room.

## Testing status

Backend tests cover call creation, active-room reuse, join authorization, leave lifecycle, participant persistence, notification creation, and Daily API failure handling. Real Daily audio/video testing requires the user’s Daily credentials, a running local backend, Chrome camera/microphone permissions, and two real authenticated family accounts. It must not be claimed as complete from mocked backend tests alone.

## Official Daily references

- [Daily REST API](https://docs.daily.co/docs/rest-api)
- [Create Room](https://docs.daily.co/reference/rest-api/rooms/create-room)
- [Create Meeting Token](https://docs.daily.co/reference/rest-api/meeting-tokens/create-meeting-token)
- [Meeting token security](https://docs.daily.co/docs/guides/privacy-and-security/meeting-tokens)
- [Daily Web SDK installation](https://docs.daily.co/docs/daily-js/installation)
- [Daily Prebuilt iframe](https://docs.daily.co/reference/daily-js/factory-methods/create-frame)
