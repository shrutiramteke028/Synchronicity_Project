import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class AuthUser {
  const AuthUser({required this.id, required this.name, required this.email});

  final int id;
  final String name;
  final String email;

  factory AuthUser.fromJson(Map<String, dynamic> json) {
    return AuthUser(
      id: json['id'] as int,
      name: json['name'] as String,
      email: json['email'] as String,
    );
  }
}

class AuthResult {
  const AuthResult({required this.accessToken, required this.user});

  final String accessToken;
  final AuthUser user;

  factory AuthResult.fromJson(Map<String, dynamic> json) {
    return AuthResult(
      accessToken: json['access_token'] as String,
      user: AuthUser.fromJson(json['user'] as Map<String, dynamic>),
    );
  }
}

class AuthApiException implements Exception {
  const AuthApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}

abstract interface class AuthTokenStore {
  Future<void> save(String token);
  Future<String?> read();
  Future<void> clear();
}

class SharedPreferencesTokenStore implements AuthTokenStore {
  static const _tokenKey = 'synchronicity_access_token';

  @override
  Future<void> save(String token) async {
    final preferences = await SharedPreferences.getInstance();
    await preferences.setString(_tokenKey, token);
  }

  @override
  Future<String?> read() async {
    final preferences = await SharedPreferences.getInstance();
    return preferences.getString(_tokenKey);
  }

  @override
  Future<void> clear() async {
    final preferences = await SharedPreferences.getInstance();
    await preferences.remove(_tokenKey);
  }
}

class AuthApiService {
  AuthApiService({
    String? baseUrl,
    http.Client? client,
    AuthTokenStore? tokenStore,
  })  : baseUrl = baseUrl ?? _defaultBaseUrl,
        _client = client ?? http.Client(),
        _tokenStore = tokenStore ?? SharedPreferencesTokenStore();

  static String get _defaultBaseUrl {
    const configured = String.fromEnvironment('API_BASE_URL');
    if (configured.isNotEmpty) return configured;
    return kIsWeb ? 'http://127.0.0.1:8000' : 'http://10.0.2.2:8000';
  }

  final String baseUrl;
  final http.Client _client;
  final AuthTokenStore _tokenStore;

  Future<AuthResult> register({
    required String name,
    required String email,
    required String password,
  }) async {
    final result = await _post('/auth/register', {
      'name': name,
      'email': email,
      'password': password,
    });
    await _tokenStore.save(result.accessToken);
    return result;
  }

  Future<AuthResult> login({
    required String email,
    required String password,
  }) async {
    final result = await _post('/auth/login', {
      'email': email,
      'password': password,
    });
    await _tokenStore.save(result.accessToken);
    return result;
  }

  Future<String?> readAccessToken() => _tokenStore.read();

  Future<void> signOut() => _tokenStore.clear();

  Future<AuthUser?> restoreSession() async {
    final token = await _tokenStore.read();
    if (token == null || token.isEmpty) return null;
    try {
      final response = await _get('/auth/me');
      return AuthUser.fromJson(response);
    } on AuthApiException catch (error) {
      if (error.statusCode == 401) await _tokenStore.clear();
      rethrow;
    }
  }

  Future<Map<String, dynamic>> _get(String path) async {
    try {
      final token = await _tokenStore.read();
      if (token == null || token.isEmpty) {
        throw const AuthApiException('Please log in again.', statusCode: 401);
      }
      final response = await _client.get(
        Uri.parse('$baseUrl$path'),
        headers: {
          'Accept': 'application/json',
          'Authorization': 'Bearer $token',
        },
      ).timeout(const Duration(seconds: 15));
      final decoded = response.body.isEmpty
          ? <String, dynamic>{}
          : jsonDecode(response.body) as Map<String, dynamic>;
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw AuthApiException(
          _messageFor(response.statusCode, decoded),
          statusCode: response.statusCode,
        );
      }
      return decoded;
    } on AuthApiException {
      rethrow;
    } on TimeoutException {
      throw const AuthApiException('This is taking longer than expected. Please try again.');
    } on FormatException {
      throw const AuthApiException('Something went wrong. Please try again.');
    } on http.ClientException {
      throw const AuthApiException('Unable to connect right now. Please check your connection and try again.');
    }
  }

  Future<AuthResult> _post(String path, Map<String, String> payload) async {
    try {
      final response = await _client
          .post(
            Uri.parse('$baseUrl$path'),
            headers: const {'Content-Type': 'application/json'},
            body: jsonEncode(payload),
          )
          .timeout(const Duration(seconds: 15));

      final decoded = response.body.isEmpty
          ? <String, dynamic>{}
          : jsonDecode(response.body) as Map<String, dynamic>;
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw AuthApiException(
          _messageFor(response.statusCode, decoded),
          statusCode: response.statusCode,
        );
      }
      return AuthResult.fromJson(decoded);
    } on AuthApiException {
      rethrow;
    } on TimeoutException {
      throw const AuthApiException(
        'This is taking longer than expected. Please try again.',
      );
    } on FormatException {
      throw const AuthApiException('Something went wrong. Please try again.');
    } on http.ClientException {
      throw const AuthApiException(
        'Unable to connect right now. Please check your connection and try again.',
      );
    }
  }

  String _messageFor(int statusCode, Map<String, dynamic> body) {
    if (statusCode >= 500) return 'Something went wrong. Please try again.';
    final detail = body['detail'];
    if (detail is String && detail.isNotEmpty && _isFamilyFriendlyDetail(detail)) return detail;
    if (statusCode == 401) return 'Incorrect email or password.';
    if (statusCode == 409) return 'An account with this email already exists.';
    return 'Unable to complete sign-in. Please try again.';
  }

  bool _isFamilyFriendlyDetail(String detail) {
    final text = ' ${detail.toLowerCase()} ';
    const internalTerms = [
      'backend', 'frontend', ' api ', 'fcm', 'firebase', 'database', 'server',
      'endpoint', 'authentication token', 'websocket', 'migration', 'scheduler',
      'error code', 'fastapi', 'exception',
    ];
    return !internalTerms.any((term) => text.contains(term));
  }
}
