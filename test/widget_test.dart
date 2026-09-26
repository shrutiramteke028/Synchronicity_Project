import 'package:flutter_test/flutter_test.dart';
import 'package:synchronicity/main.dart';

void main() {
  testWidgets('Synchronicity app launches the welcome screen', (tester) async {
    await tester.pumpWidget(const SynchronicityApp());

    expect(find.textContaining('Find time for the'), findsOneWidget);
    expect(find.text('Get Started'), findsOneWidget);
  });
}
