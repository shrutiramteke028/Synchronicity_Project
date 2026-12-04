import 'notification_display_stub.dart' if (dart.library.html) 'notification_display_web.dart';
Future<bool> showBrowserNotification({required String title, required String body, String? link}) => showPlatformNotification(title: title, body: body, link: link);
void listenForBrowserNotificationClicks(void Function(String link) onLink) => listenPlatformNotificationClicks(onLink);
