import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../models/app_models.dart';
import 'auth_api_service.dart';

class FamilyMembership {
  const FamilyMembership({this.family, this.role});

  final Family? family;
  final UserRole? role;

  bool get hasFamily => family != null;

  factory FamilyMembership.fromJson(Map<String, dynamic> json) {
    final familyJson = json['family'];
    return FamilyMembership(
      family: familyJson is Map<String, dynamic>
          ? Family(
              id: familyJson['id'] as int?,
              name: familyJson['name'] as String,
              invitationLink: '',
            )
          : null,
      role: _parseRole(json['role'] as String?),
    );
  }

  static UserRole? _parseRole(String? value) {
    switch (value) {
      case 'ADMIN':
        return UserRole.admin;
      case 'MEMBER':
        return UserRole.member;
      default:
        return null;
    }
  }
}

class FamilyApiService {
  FamilyApiService({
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

  Future<FamilyMembership> getMyFamily() async {
    final response = await _request('GET', '/family/me');
    return FamilyMembership.fromJson(response);
  }

  Future<FamilyMembership> createFamily(String name) async {
    final response = await _request(
      'POST',
      '/family',
      payload: {'name': name},
    );
    final familyJson = response['family'] as Map<String, dynamic>;
    final role = response['role'] as String?;
    return FamilyMembership(
      family: Family(
        id: familyJson['id'] as int?,
        name: familyJson['name'] as String,
        invitationLink: '',
      ),
      role: FamilyMembership._parseRole(role),
    );
  }

  Future<Map<String, dynamic>> _request(
    String method,
    String path, {
    Map<String, String>? payload,
  }) async {
    final token = await _tokenStore.read();
    if (token == null || token.isEmpty) {
      throw const AuthApiException('Please log in again.');
    }

    try {
      final uri = Uri.parse('$baseUrl$path');
      final headers = <String, String>{
        'Accept': 'application/json',
        'Authorization': 'Bearer $token',
      };
      final response = method == 'POST'
          ? await _client
              .post(
                uri,
                headers: {...headers, 'Content-Type': 'application/json'},
                body: jsonEncode(payload),
              )
              .timeout(const Duration(seconds: 15))
          : await _client.get(uri, headers: headers).timeout(
                const Duration(seconds: 15),
              );

      final decoded = response.body.isEmpty
          ? <String, dynamic>{}
          : jsonDecode(response.body) as Map<String, dynamic>;
      if (response.statusCode < 200 || response.statusCode >= 300) {
        final detail = decoded['detail'];
        throw AuthApiException(
          detail is String && detail.isNotEmpty
              ? detail
              : 'Unable to update family information.',
          statusCode: response.statusCode,
        );
      }
      return decoded;
    } on AuthApiException {
      rethrow;
    } on TimeoutException {
      throw const AuthApiException(
        'The backend took too long to respond. Please try again.',
      );
    } on FormatException {
      throw const AuthApiException('The backend returned an invalid response.');
    } on http.ClientException {
      throw const AuthApiException(
        'The backend is unavailable. Check that FastAPI is running and try again.',
      );
    }
  }
}
