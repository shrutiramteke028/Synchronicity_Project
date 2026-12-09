import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:synchronicity/services/auth_api_service.dart';
import 'package:synchronicity/services/children_api_service.dart';

class _TokenStore implements AuthTokenStore {
  _TokenStore(this.value);
  final String? value;
  @override
  Future<String?> read() async => value;
  @override
  Future<void> save(String token) async {}
  @override
  Future<void> clear() async {}
}

void main() {
  test('loads family children with authenticated API request', () async {
    var requested = false;
    final client = MockClient((request) async {
      requested = request.url.path == '/children' && request.headers['authorization'] == 'Bearer session-token';
      return http.Response(jsonEncode({'children': [
        {'id': 5, 'family_id': 9, 'name': 'Aarav'},
      ]}), 200);
    });
    final service = ChildrenApiService(baseUrl: 'https://api.example.test', client: client, tokenStore: _TokenStore('session-token'));
    final children = await service.listChildren();
    expect(requested, isTrue);
    expect(children.single['id'], 5);
    expect(children.single['name'], 'Aarav');
  });

  test('requires an existing authenticated session', () async {
    final service = ChildrenApiService(baseUrl: 'https://api.example.test', client: MockClient((_) async => http.Response('{}', 200)), tokenStore: _TokenStore(null));
    await expectLater(service.listChildren(), throwsA(isA<AuthApiException>()));
  });

  test('maps unexpected JSON response shapes to a user-safe API error', () async {
    final service = ChildrenApiService(
      baseUrl: 'https://api.example.test',
      client: MockClient((_) async => http.Response('[]', 200)),
      tokenStore: _TokenStore('session-token'),
    );
    await expectLater(service.listChildren(), throwsA(isA<AuthApiException>()));
  });
}
