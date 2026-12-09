# Synchronicity LiveKit Family Calling

Family calling uses LiveKit Cloud through the official `livekit_client` Flutter SDK. The backend issues short-lived participant JWTs after authenticating the user and verifying approved family membership. The existing `family_calls` and `family_call_participants` tables remain the source of truth for ACTIVE/ENDED state.

## LiveKit Cloud configuration

Create a LiveKit Cloud project and set these values in `backend/.env`:

```env
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=your-server-side-api-key
LIVEKIT_API_SECRET=your-server-side-api-secret
LIVEKIT_TOKEN_EXPIRY_SECONDS=3600
```

Never put `LIVEKIT_API_SECRET` in Flutter, Web assets, Firebase configuration, or a committed file. The Flutter application receives only the LiveKit WebSocket URL and a short-lived participant token.

The backend generates a family-scoped room name such as `synch-family-<family-id>-<random-id>`. LiveKit creates the room when the first authenticated participant connects, so the initiating member can join alone immediately. A second approved family member receives a separate token for the same room name.

## Backend setup on Windows PowerShell

From the project directory:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and add DATABASE_URL, JWT_SECRET, and LiveKit credentials
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The call endpoints remain:

- `POST /calls/start` — create or reuse the family ACTIVE call and issue the initiating participant token.
- `POST /calls/{call_id}/join` — verify the caller belongs to the same approved family and issue a token for the existing room.
- `GET /calls/active` — return the current family ACTIVE call.
- `POST /calls/{call_id}/leave` — mark the participant left and end the call only when no active participants remain.

## Flutter setup on Windows PowerShell

In a second PowerShell window:

```powershell
cd <project-root>
flutter pub get
flutter analyze
flutter test
flutter run -d chrome --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

For Android, use the backend address reachable from the device or emulator instead of `127.0.0.1`. Camera and microphone permissions must be allowed by the browser or mobile operating system.

## Manual two-account acceptance test

1. Log in as Member A and start a family call.
2. Confirm the LiveKit interface opens immediately with only Member A present.
3. Confirm the local camera preview and microphone state are visible when permissions are granted.
4. Log in as Member B in a separate browser profile and join the same ACTIVE family call.
5. Confirm both members appear in the LiveKit participant grid and can see/hear one another.
6. Toggle microphone and camera controls for each member.
7. Use Switch camera on a device with more than one camera; on unsupported devices the UI reports that switching is unavailable.
8. Have Member A leave while Member B remains connected. Confirm the backend call remains ACTIVE.
9. Have Member B leave. Confirm the backend call becomes ENDED.
10. Start another call and confirm a new active call can be created.

Real media behavior requires valid LiveKit credentials, a running backend, camera/microphone permissions, and two real authenticated family accounts. Backend mocks and unit tests do not prove real audio/video connectivity.
