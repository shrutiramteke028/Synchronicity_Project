import 'package:firebase_core/firebase_core.dart';

/// Firebase Web configuration is supplied at build time so no project-specific
/// configuration or credential material is committed to the repository.
class DefaultFirebaseOptions {
  static FirebaseOptions get web {
    const apiKey = String.fromEnvironment('FCM_WEB_API_KEY');
    const appId = String.fromEnvironment('FCM_WEB_APP_ID');
    const authDomain = String.fromEnvironment(
      'FCM_WEB_AUTH_DOMAIN',
      defaultValue: 'synchronicity-app-0505.firebaseapp.com',
    );
    const storageBucket = String.fromEnvironment(
      'FCM_WEB_STORAGE_BUCKET',
      defaultValue: 'synchronicity-app-0505.firebasestorage.app',
    );
    if (apiKey.isEmpty || appId.isEmpty) {
      throw StateError(
        'Missing FCM_WEB_API_KEY or FCM_WEB_APP_ID. '
        'Supply the Firebase Web app values with --dart-define.',
      );
    }
    return const FirebaseOptions(
      apiKey: apiKey,
      appId: appId,
      authDomain: authDomain,
      projectId: 'synchronicity-app-0505',
      storageBucket: storageBucket,
      messagingSenderId: '993476672345',
    );
  }
}
