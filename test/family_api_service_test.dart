import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:synchronicity/models/app_models.dart';
import 'package:synchronicity/services/auth_api_service.dart';
import 'package:synchronicity/services/family_api_service.dart';

class MemoryTokenStore implements AuthTokenStore {
  @override
  String? token = 'test-token';

  @override
  Future<void> clear() async => token = null;

  @override
  Future<String?> read() async => token;

  @override
  Future<void> save(String value) async => token = value;
}

class FakeFamilyClient extends http.BaseClient {
  FakeFamilyClient(this.handler);

  final http.Response Function(http.Request request) handler;

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    final response = handler(request as http.Request);
    return http.StreamedResponse(
      Stream.value(utf8.encode(response.body)),
      response.statusCode,
      headers: response.headers,
      request: request,
    );
  }
}

void main() {
  test('parses an authenticated no-family response', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.url.path, '/family/me');
        expect(request.headers['authorization'], 'Bearer test-token');
        return http.Response(jsonEncode({'has_family': false}), 200);
      }),
    );

    final result = await service.getMyFamily();

    expect(result.hasFamily, isFalse);
    expect(result.family, isNull);
  });

  test('parses an existing family and role', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient(
        (_) => http.Response(
          jsonEncode({
            'has_family': true,
            'family': {'id': 4, 'name': 'The Ramteke Family', 'creator_id': 7},
            'role': 'ADMIN',
          }),
          200,
        ),
      ),
    );

    final result = await service.getMyFamily();

    expect(result.family?.id, 4);
    expect(result.family?.name, 'The Ramteke Family');
    expect(result.role, UserRole.admin);
  });

  test('creates a family from the entered name and parses the admin role', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.url.path, '/family');
        expect(jsonDecode(request.body), {'name': 'The Ramteke Family'});
        return http.Response(
          jsonEncode({
            'family': {'id': 9, 'name': 'The Ramteke Family', 'creator_id': 7},
            'role': 'ADMIN',
          }),
          201,
        );
      }),
    );

    final result = await service.createFamily('The Ramteke Family');

    expect(result.family?.id, 9);
    expect(result.role, UserRole.admin);
  });

  test('surfaces already-member errors without hiding the backend message', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient(
        (_) => http.Response(
          jsonEncode({'detail': 'You already belong to a family'}),
          409,
        ),
      ),
    );

    expect(
      () => service.createFamily('Another Family'),
      throwsA(
        isA<AuthApiException>()
            .having((error) => error.statusCode, 'status code', 409)
            .having(
              (error) => error.message,
              'message',
              'You already belong to a family',
            ),
      ),
    );
  });
}
