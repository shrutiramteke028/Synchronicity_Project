# Incoming family call notification and ringing

This increment adds family-scoped call events over the existing authenticated `/ws/family` socket and call lifecycle endpoints. Set `INCOMING_CALL_TIMEOUT_SECONDS` on the backend (default `30`) to control client ringing and missed-call cutoff. Existing JWT, family membership, LiveKit token, and FCM configuration remain required; do not place `LIVEKIT_API_KEY` or `LIVEKIT_API_SECRET` in Flutter configuration.

## Backend endpoints

- `POST /calls/start`: creates/reuses the active family call, issues only the authenticated caller's LiveKit token, broadcasts `call.incoming` to other live family sockets, and sends the existing FCM call-start notification.
- `POST /calls/{id}/join`: validates the call is active and family-scoped, issues a server-signed participant token, records participation and broadcasts `call.accepted`.
- `POST /calls/{id}/decline`: verifies approved family membership; records no participant and returns no token; notifies the caller through existing FCM and `call.declined` event.
- `POST /calls/{id}/cancel`: caller-only cancellation and family-scoped `call.cancelled` event.
- `POST /calls/{id}/missed`: after the configured timeout, marks an unanswered call missed and notifies the caller.

Flutter uses the existing dashboard-owned authenticated realtime connection. Incoming prompts are deduplicated by call ID, show Accept/Decline, and trigger an alert system sound while ringing. The receiver joining uses the normal protected join endpoint. Background delivery is via existing FCM; WebSockets are only used while a client is connected.

## Setup / verification

1. Apply the project's existing Alembic migrations and configure database, JWT, LiveKit server URL/key/secret, Firebase Admin credentials and FCM app configuration as in `LIVEKIT_CALL_SETUP.md` and the main README.
2. Configure API URL in Flutter as appropriate for the deployment. Enable WebSocket upgrade/proxy support (`/ws/family`) and HTTPS/WSS in production.
3. Set `INCOMING_CALL_TIMEOUT_SECONDS` as desired; restart backend, then rebuild Flutter.
4. Sign in with two approved accounts belonging to the same family in separate sessions. Start a call on one account and accept/decline on the other. Verify FCM separately with the receiving browser/app backgrounded.

The source archive was not connected to a running database, Firebase project, or LiveKit deployment in this workspace. End-to-end two-account tests therefore require deployment credentials and were not performed here.
