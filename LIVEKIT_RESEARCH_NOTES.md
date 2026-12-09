# LiveKit migration research notes

Verified 2026-12-05 from official sources:

- Flutter quickstart: https://docs.livekit.io/transport/sdk-platforms/flutter/
  - Install `livekit_client`.
  - Connect with `Room.connect(url, token, roomOptions: RoomOptions(adaptiveStream: true, dynacast: true))`.
  - Publish with `room.localParticipant.setCameraEnabled(true)` and `setMicrophoneEnabled(true)`.
  - Web needs `<meta name="permissions-policy" content="interest-cohort=(), microphone=*, camera=*">`.
- Flutter API reference: https://docs.livekit.io/reference/client-sdk-flutter/index.html
  - `VideoTrackRenderer(track)` renders local/remote video.
  - Room supports `createListener`, `disconnect`, `dispose`, and `remoteParticipants`.
  - Audio is automatically played when subscribed; `AudioManager`/hardware APIs support speaker routing.
- Flutter package: https://pub.dev/packages/livekit_client
  - Current package observed: `livekit_client 2.14.0`, supports Android, iOS, Web, macOS, Windows, Linux.
- Local participant API: https://pub.dev/documentation/livekit_client/latest/livekit_client/LocalParticipant-class.html
  - `videoTrackPublications`, `setCameraEnabled`, `setMicrophoneEnabled`, and participant track APIs.
- Room API: https://pub.dev/documentation/livekit_client/latest/livekit_client/Room-class.html
  - `connectionState`, `localParticipant`, `remoteParticipants`, `createListener`, `disconnect`, `dispose`.
- Video renderer: https://pub.dev/documentation/livekit_client/latest/livekit_client/VideoTrackRenderer-class.html
  - Constructor accepts a `VideoTrack`.
- Camera switching: https://docs.livekit.io/reference/client-sdk-flutter/livekit_client/LocalVideoTrackExt/switchCamera.html
  - `LocalVideoTrack.switchCamera(String deviceId, {bool fastSwitch = false})`.
- LiveKit tokens: https://docs.livekit.io/frontends/reference/tokens-grants/
  - Tokens are JWTs signed with API secret; use opaque identity and room name.
  - Python example uses `api.AccessToken(api_key, api_secret).with_identity(...).with_grants(api.VideoGrants(room_join=True, room=...)).to_jwt()`.
- Python package: https://pypi.org/project/livekit-api/
  - `livekit-api 2.0.1` observed; server credentials may be provided by `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and `LIVEKIT_API_SECRET`.
  - Verified signatures in sandbox: `AccessToken.with_identity`, `.with_name`, `.with_ttl(timedelta)`, `.with_grants(VideoGrants)`, `.to_jwt()`.
