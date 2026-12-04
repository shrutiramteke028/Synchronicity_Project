import 'dart:html' as html;
Future<bool> showPlatformNotification({required String title, required String body, String? link}) async {
  if (!html.Notification.supported) return false;
  var permission = html.Notification.permission;
  if (permission == 'default') permission = await html.Notification.requestPermission();
  if (permission != 'granted') return false;
  final notification = html.Notification(title, body: body);
  if (link != null && link.isNotEmpty) {
    notification.onClick.listen((_) { html.window.postMessage(<String, String>{'type': 'synchronicity-notification-click', 'deep_link': link}, '*'); notification.close(); });
  }
  return true;
}
void listenPlatformNotificationClicks(void Function(String link) onLink) {
  html.window.onMessage.listen((event) {
    final data = event.data;
    if (data is Map && data['type'] == 'synchronicity-notification-click') {
      final link = data['deep_link'];
      if (link is String && link.isNotEmpty) onLink(link);
    }
  });
}
