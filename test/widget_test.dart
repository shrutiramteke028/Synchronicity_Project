import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:synchronicity/main.dart';

void main() {
  testWidgets('Synchronicity app launches the welcome screen', (tester) async {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    await tester.pumpWidget(const SynchronicityApp());
    await tester.pumpAndSettle();

    expect(find.textContaining('Find time for the'), findsOneWidget);
    expect(find.text('Get Started'), findsOneWidget);
  });
}
