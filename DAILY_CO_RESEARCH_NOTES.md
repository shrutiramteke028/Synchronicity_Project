# Daily.co Integration Research Notes

These notes preserve the official references used for the Step 13 implementation.

- Daily’s current Flutter SDK documentation describes the Daily Client SDK for Flutter as a mobile SDK, and the published `daily_flutter` package metadata lists Android and iOS platforms. Source: https://docs.daily.co/reference/flutter and https://pub.dev/packages/daily_flutter
- Daily’s official Web SDK installation documentation supports `@daily-co/daily-js` through a CDN script tag and exposes the global `DailyIframe`. The implementation pins `@daily-co/daily-js@0.89.1` in `web/index.html`. Source: https://docs.daily.co/docs/daily-js/installation
- Daily `createFrame(parentEl, options)` embeds Daily Prebuilt in an iframe attached to a supplied DOM element. Source: https://docs.daily.co/reference/daily-js/factory-methods/create-frame
- Daily meeting tokens should specify a room and expiry. The implementation creates tokens server-side with `room_name`, `user_id`, `user_name`, `exp`, and `eject_at_token_exp`. Source: https://docs.daily.co/reference/rest-api/meeting-tokens/create-meeting-token and https://docs.daily.co/docs/guides/privacy-and-security/meeting-tokens
- Daily private rooms can be created through the REST API with room expiry and participant limits. The implementation creates private rooms with `privacy: private`, an expiry, a family-sized participant limit, and room ejection at expiry. Source: https://docs.daily.co/reference/rest-api/rooms/create-room
- Daily participant events include `participant-joined`, `participant-updated`, and `participant-left`; the implementation listens to these events and refreshes the displayed participant count while Daily Prebuilt renders the actual feeds and controls. Source: https://docs.daily.co/reference/daily-js/events/participant-events

The Daily API key is backend-only. Flutter receives only the room URL and short-lived user-specific meeting token.
