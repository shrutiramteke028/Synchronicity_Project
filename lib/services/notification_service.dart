import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import '../firebase_options.dart';
import '../models/app_models.dart';
import 'family_api_service.dart';
import 'notification_display.dart';

class NotificationDeepLinkParser {
  const NotificationDeepLinkParser();
  NotificationDeepLink? parse(String? value) {
    if (value == null || value.isEmpty) return null;
    final uri = Uri.tryParse(value);
    if (uri == null || uri.scheme != 'synchronicity') return null;
    final familyId = int.tryParse(uri.host == 'family' && uri.pathSegments.isNotEmpty ? uri.pathSegments.first : '');
    if (uri.host == 'invitation') {
      final code = uri.pathSegments.isEmpty ? null : uri.pathSegments.last;
      if (code == null || code.isEmpty || code.length > 128) return null;
      return NotificationDeepLink(destination: 'invitation', invitationCode: code);
    }
    if (uri.host == 'family' && familyId != null && uri.pathSegments.length >= 2) {
      final destination = uri.pathSegments[1];
      if (destination == 'availability' || destination == 'members' || destination == 'location' || destination == 'children') return NotificationDeepLink(destination: destination, familyId: familyId);
      if (destination == 'call' && uri.pathSegments.length >= 3) {
        final callId = int.tryParse(uri.pathSegments[2]);
        if (callId != null) return NotificationDeepLink(destination: 'call', familyId: familyId, callId: callId);
      }
    }
    return null;
  }
}

Future<void> _initializeFirebase() => Firebase.initializeApp(
      options: kIsWeb ? DefaultFirebaseOptions.web : null,
    );

@pragma('vm:entry-point')
Future<void> firebaseMessagingBackgroundHandler(RemoteMessage message) async {
  try {
    await _initializeFirebase();
    debugPrint('FCM background message received: ${message.messageId ?? 'unknown'}');
  } catch (error) {
    debugPrint('FCM background initialization failed: ${error.runtimeType}');
  }
}

class NotificationService {
  NotificationService({FamilyApiService? api}) : _api = api ?? FamilyApiService();
  final FamilyApiService _api;
  FirebaseMessaging? _messaging;
  final FlutterLocalNotificationsPlugin _local = FlutterLocalNotificationsPlugin();
  final NotificationDeepLinkParser parser = const NotificationDeepLinkParser();
  String? _latestToken;
  bool _initialized = false;

  Future<void> initialize(GlobalKey<NavigatorState> navigatorKey) async {
    try {
      await _initializeFirebase();
      _messaging = FirebaseMessaging.instance;
      _initialized = true;
      debugPrint('FCM initialization succeeded (${kIsWeb ? 'web' : 'native'})');
    } catch (error) {
      debugPrint('FCM initialization unavailable: ${error.runtimeType}');
      return;
    }
    FirebaseMessaging.onBackgroundMessage(firebaseMessagingBackgroundHandler);
    final settings = await _messaging!.requestPermission(alert: true, badge: true, sound: true, provisional: true);
    debugPrint('FCM permission status: ${settings.authorizationStatus.name}');
    if (!kIsWeb) {
      const localSettings = InitializationSettings(android: AndroidInitializationSettings('@mipmap/ic_launcher'));
      await _local.initialize(localSettings, onDidReceiveNotificationResponse: (response) => _navigate(navigatorKey, response.payload));
    } else {
      listenForBrowserNotificationClicks((link) => _navigate(navigatorKey, link));
    }
    try {
      _latestToken = await _getToken();
      debugPrint('FCM token retrieval: ${_latestToken == null ? 'unavailable' : 'succeeded'}');
    } catch (error) {
      debugPrint('FCM token retrieval failed: ${error.runtimeType}');
    }
    _messaging!.onTokenRefresh.listen((refreshedToken) async {
      _latestToken = refreshedToken;
      debugPrint('FCM token refresh received; authenticated registration will be attempted');
      await registerCurrentDevice();
    });
    FirebaseMessaging.onMessage.listen((message) async {
      debugPrint('FCM foreground message received: ${message.messageId ?? 'unknown'}');
      await _showForeground(message);
    });
    FirebaseMessaging.onMessageOpenedApp.listen((message) => _navigate(navigatorKey, _linkFrom(message)));
    final initial = await _messaging!.getInitialMessage();
    if (initial != null) _navigate(navigatorKey, _linkFrom(initial));
  }

  Future<String?> _getToken() {
    const vapidKey = String.fromEnvironment('FCM_WEB_VAPID_KEY');
    if (kIsWeb && vapidKey.isNotEmpty) return _messaging!.getToken(vapidKey: vapidKey);
    return _messaging!.getToken();
  }

  Future<bool> registerCurrentDevice() async {
    try {
      if (_messaging == null) {
        _messaging = FirebaseMessaging.instance;
        _initialized = true;
      }
      final token = _latestToken ?? await _getToken();
      _latestToken = token;
      if (token == null || token.isEmpty) return false;
      await _api.registerNotificationDevice(token: token, platform: kIsWeb ? 'web' : defaultTargetPlatform.name);
      debugPrint('FCM device registration succeeded (token withheld)');
      return true;
    } catch (error) {
      debugPrint('FCM device registration deferred: ${error.runtimeType}');
      return false;
    }
  }

  Future<void> unregisterCurrentDevice() async {
    try {
      _messaging ??= FirebaseMessaging.instance;
      final token = _latestToken ?? await _getToken();
      if (token == null || token.isEmpty) return;
      await _api.unregisterNotificationDevice(token);
      _latestToken = null;
    } catch (error) {
      debugPrint('FCM device unregistration deferred: ${error.runtimeType}');
    }
  }

  Future<void> showDailyRoutineReminder({required String deepLink}) async {
    const title = 'Daily routine check-in';
    const body = 'When convenient, update today’s children’s routines together.';
    if (kIsWeb) {
      await showBrowserNotification(title: title, body: body, link: deepLink);
      return;
    }
    await _local.show(1501, title, body,
        const NotificationDetails(android: AndroidNotificationDetails('synchronicity', 'Synchronicity')),
        payload: deepLink);
  }

  String? _linkFrom(RemoteMessage message) => message.data['deep_link'] as String?;
  Future<void> _showForeground(RemoteMessage message) async {
    final title = message.notification?.title ?? 'Synchronicity';
    final body = message.notification?.body ?? 'A family update is available.';
    final link = _linkFrom(message);
    if (kIsWeb) {
      final shown = await showBrowserNotification(title: title, body: body, link: link);
      debugPrint('FCM browser notification display: ${shown ? 'shown' : 'not shown'}');
      return;
    }
    await _local.show(message.hashCode, title, body, const NotificationDetails(android: AndroidNotificationDetails('synchronicity', 'Synchronicity')), payload: link);
    debugPrint('FCM native foreground notification displayed');
  }
  void _navigate(GlobalKey<NavigatorState> key, String? link) {
    final parsed = parser.parse(link);
    if (parsed == null) return;
    key.currentState?.pushNamed('/notification', arguments: parsed);
  }
}
