# Synchronicity Phase 2 Step 12

## Scope

Step 12 preserves Steps 1–11 and adds session restoration, family-context restoration, notification-center read state, authenticated notification deep-link routing, FCM lifecycle cleanup, resilient WebSocket envelopes/reconnect handling, persisted Harmony recommendations, family scheduling proposals, proposal responses, confirmation revalidation, scheduling notifications, and structured proposal feedback.

Google Calendar remains read-only. Confirmation rechecks manual availability, Emergency Busy, sleep schedules, and connected Google Calendar free/busy; it never creates a Google Calendar event. Family calling is documented separately in `LIVEKIT_CALL_SETUP.md`.

## Database migration

Apply migrations incrementally against the configured PostgreSQL database:

```sh
cd backend
alembic upgrade head
```

The Step 12 migrations are additive:

- `0009_step12_notifications_scheduling`: adds `notification_history.is_read` and creates `harmony_recommendations`, `scheduling_proposals`, and `proposal_responses`.
- `0010_proposal_preferred_time`: adds structured `proposal_responses.preferred_time` feedback.

Do not reset, drop, truncate, or recreate the database.

## Backend launch

```sh
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
# Configure the required PostgreSQL, JWT, Firebase, and optional Google Calendar values.
alembic upgrade head
uvicorn app.main:app --reload
```

## Flutter launch

From the project root:

```sh
flutter pub get
flutter analyze
flutter test
flutter run
```

Configure the existing API base URL and Firebase platform settings using the project’s existing configuration. FCM registration is refreshed on token changes and unregistered before logout; the backend does not expose credentials in this project archive.

## Scheduling API workflow

1. `POST /harmony/runs` calculates and persists family-scoped recommendations.
2. `GET /harmony/runs/{run_id}` retrieves a persisted recommendation run record.
3. `POST /harmony/runs/{run_id}/proposals` creates a family-scoped proposal.
4. `GET /harmony/proposals` lists proposals for the authenticated family.
5. `POST /harmony/proposals/{proposal_id}/respond` records `ACCEPT` or `DECLINE`, an optional reason, and an optional `preferred_time`.
6. `POST /harmony/proposals/{proposal_id}/confirm` revalidates authoritative constraints before confirmation.
7. `POST /harmony/proposals/{proposal_id}/cancel` cancels a proposal for its proposer or family admin.

Responses are family-authorized. Confirmation failure marks the proposal invalid with a reason so another proposal can be created.

## Validation evidence

Backend validation in the Manus sandbox:

- Python compilation: passed.
- Backend regression suite: **82 passed**, 152 warnings.
- Alembic metadata: head `0010_proposal_preferred_time`.
- Flutter/Dart validation: not run because Flutter and Dart are unavailable in the sandbox; run `flutter analyze` and `flutter test` locally.
