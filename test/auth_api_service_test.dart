import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:flutter_test/flutter_test.dart';
import 'package:synchronicity/services/auth_api_service.dart';

class MemoryTokenStore implements AuthTokenStore {
  String? token;

  @override
  Future<void> clear() async => token = null;

  @override
  Future<String?> read() async => token;

  @override
  Future<void> save(String value) async => token = value;
}

class FakeAuthClient extends http.BaseClient {
  FakeAuthClient(this.handler);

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

Map<String, dynamic> userJson() => {
      'id': 7,
      'name': 'Ishvari',
      'email': 'ishvari@example.com',
    };

Map<String, dynamic> authJson() => {
      'access_token': 'test-token',
      'token_type': 'bearer',
      'user': userJson(),
    };

void main() {
  test('handles successful login and stores the JWT', () async {
    final store = MemoryTokenStore();
    final client = FakeAuthClient((request) {
      expect(request.url.path, '/auth/login');
      expect(jsonDecode(request.body), {
        'email': 'ishvari@example.com',
        'password': 'password123',
      });
      return http.Response(jsonEncode(authJson()), 200);
    });
    final service = AuthApiService(
      baseUrl: 'http://test',
      client: client,
      tokenStore: store,
    );

    final result = await service.login(
      email: 'ishvari@example.com',
      password: 'password123',
    );

    expect(result.user.name, 'Ishvari');
    expect(await service.readAccessToken(), 'test-token');
  });

  test('handles successful registration with the exact backend payload', () async {
    final store = MemoryTokenStore();
    final client = FakeAuthClient((request) {
      expect(request.url.path, '/auth/register');
      expect(jsonDecode(request.body), {
        'name': 'Ishvari',
        'email': 'ishvari@example.com',
        'password': 'password123',
      });
      return http.Response(jsonEncode(authJson()), 201);
    });
    final service = AuthApiService(
      baseUrl: 'http://test',
      client: client,
      tokenStore: store,
    );

    final result = await service.register(
      name: 'Ishvari',
      email: 'ishvari@example.com',
      password: 'password123',
    );

    expect(result.user.id, 7);
    expect(store.token, 'test-token');
  });

  test('surfaces duplicate email errors from the backend', () async {
    final service = AuthApiService(
      baseUrl: 'http://test',
      client: FakeAuthClient(
        (_) => http.Response(jsonEncode({'detail': 'Email is already registered'}), 409),
      ),
      tokenStore: MemoryTokenStore(),
    );

    expect(
      () => service.register(
        name: 'Ishvari',
        email: 'ishvari@example.com',
        password: 'password123',
      ),
      throwsA(
        isA<AuthApiException>()
            .having((error) => error.statusCode, 'status code', 409)
            .having((error) => error.message, 'message', 'Email is already registered'),
      ),
    );
  });

  test('surfaces invalid credentials errors from the backend', () async {
    final service = AuthApiService(
      baseUrl: 'http://test',
      client: FakeAuthClient(
        (_) => http.Response(jsonEncode({'detail': 'Invalid email or password'}), 401),
      ),
      tokenStore: MemoryTokenStore(),
    );

    expect(
      () => service.login(email: 'wrong@example.com', password: 'wrongpass'),
      throwsA(
        isA<AuthApiException>()
            .having((error) => error.statusCode, 'status code', 401)
            .having((error) => error.message, 'message', 'Invalid email or password'),
      ),
    );
  });

  test('restores the persisted session through the protected profile endpoint', () async {
    final store = MemoryTokenStore()..token = 'persisted-token';
    final service = AuthApiService(
      baseUrl: 'http://test',
      client: FakeAuthClient((request) {
        expect(request.url.path, '/auth/me');
        expect(request.headers['Authorization'], 'Bearer persisted-token');
        return http.Response(jsonEncode(userJson()), 200);
      }),
      tokenStore: store,
    );

    final user = await service.restoreSession();

    expect(user?.email, 'ishvari@example.com');
    expect(store.token, 'persisted-token');
  });

  test('clears an invalid persisted session token', () async {
    final store = MemoryTokenStore()..token = 'expired-token';
    final service = AuthApiService(
      baseUrl: 'http://test',
      client: FakeAuthClient(
        (_) => http.Response(jsonEncode({'detail': 'Invalid authentication token'}), 401),
      ),
      tokenStore: store,
    );

    await expectLater(service.restoreSession(), throwsA(isA<AuthApiException>()));
    expect(store.token, isNull);
  });
}
