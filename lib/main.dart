import 'package:flutter/material.dart';

import 'models/app_models.dart';
import 'screens/notification_destination_screen.dart';
import 'screens/session_bootstrap_screen.dart';
import 'services/notification_service.dart';
import 'theme/app_typography.dart';

final GlobalKey<NavigatorState> appNavigatorKey = GlobalKey<NavigatorState>();

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const SynchronicityApp());
  await NotificationService().initialize(appNavigatorKey);
}

class SynchronicityApp extends StatelessWidget {
  const SynchronicityApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
        navigatorKey: appNavigatorKey,
        title: 'Synchronicity',
        debugShowCheckedModeBanner: false,
        theme: buildAppTheme(),
        home: const SessionBootstrapScreen(),
        onGenerateRoute: (settings) {
          if (settings.name == '/notification' && settings.arguments is NotificationDeepLink) {
            return MaterialPageRoute<void>(
              builder: (_) => NotificationDestinationScreen(
                link: settings.arguments! as NotificationDeepLink,
              ),
            );
          }
          return null;
        },
      );
}
