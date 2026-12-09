import 'package:flutter_test/flutter_test.dart';

import 'package:synchronicity/services/notification_service.dart';

void main() {
  const parser = NotificationDeepLinkParser();

  test('parses family availability deep link', () {
    final link = parser.parse('synchronicity://family/42/availability');
    expect(link?.destination, 'availability');
    expect(link?.familyId, 42);
  });

  test('parses invitation deep link', () {
    final link = parser.parse('synchronicity://invitation/ABC123');
    expect(link?.destination, 'invitation');
    expect(link?.invitationCode, 'ABC123');
  });

  test('parses family call deep link', () {
    final link = parser.parse('synchronicity://family/42/call/17');
    expect(link?.destination, 'call');
    expect(link?.familyId, 42);
    expect(link?.callId, 17);
  });

  test('parses family children and incident destination', () {
    final link = parser.parse('synchronicity://family/42/children');
    expect(link?.destination, 'children');
    expect(link?.familyId, 42);
  });

  test('rejects invalid and unsupported deep links', () {
    expect(parser.parse(null), isNull);
    expect(parser.parse('https://example.com/family/42'), isNull);
    expect(parser.parse('synchronicity://family/not-a-number/members'), isNull);
  });
}
