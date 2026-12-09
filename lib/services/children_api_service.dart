import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import 'auth_api_service.dart';

class ChildrenApiService {
  ChildrenApiService({String? baseUrl, http.Client? client, AuthTokenStore? tokenStore})
      : baseUrl = baseUrl ?? _defaultBaseUrl,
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

  Future<List<Map<String, dynamic>>> listChildren() async =>
      _maps((await _request('GET', '/children'))['children']);

  Future<Map<String, dynamic>> createChild(Map<String, dynamic> values) => _request('POST', '/children', values);
  Future<Map<String, dynamic>> updateChild(int id, Map<String, dynamic> values) => _request('PATCH', '/children/$id', values);
  Future<void> deleteChild(int id) async { await _request('DELETE', '/children/$id'); }

  Future<List<Map<String, dynamic>>> listRoutines(int childId) async =>
      _maps((await _request('GET', '/children/$childId/routines'))['routines']);
  Future<Map<String, dynamic>> createRoutine(int childId, Map<String, dynamic> values) =>
      _request('POST', '/children/$childId/routines', values);
  Future<Map<String, dynamic>> updateRoutine(int childId, int routineId, Map<String, dynamic> values) =>
      _request('PATCH', '/children/$childId/routines/$routineId', values);
  Future<void> deleteRoutine(int childId, int routineId) async {
    await _request('DELETE', '/children/$childId/routines/$routineId');
  }

  Future<Map<String, dynamic>> daily(int childId, DateTime date) =>
      _request('GET', '/children/$childId/daily?activity_date=${_date(date)}');
  Future<Map<String, dynamic>> overrideSchedule(int childId, int occurrenceId, DateTime date, Map<String, dynamic> values) =>
      _request('PATCH', '/children/$childId/daily/$occurrenceId/schedule?activity_date=${_date(date)}', values);
  Future<Map<String, dynamic>> updateStatuses(int childId, DateTime date, List<Map<String, dynamic>> updates) =>
      _request('PUT', '/children/$childId/daily/${_date(date)}/statuses', {'updates': updates});
  Future<Map<String, dynamic>> weeklyProgress(int childId, DateTime weekStart) =>
      _request('GET', '/children/$childId/weekly-progress?week_start=${_date(weekStart)}');

  Future<List<Map<String, dynamic>>> weeklyReportHistory({int? childId}) async =>
      _maps((await _request('GET', '/children/weekly-reports${childId == null ? '' : '?child_id=$childId'}'))['reports']);

  Future<Map<String, dynamic>> reportIncident(int childId, String category, String description) =>
      _request('POST', '/children/$childId/incidents', {'category': category, 'description': description});
  Future<List<Map<String, dynamic>>> listIncidents({int? childId}) async =>
      _maps((await _request('GET', '/children/incidents${childId == null ? '' : '?child_id=$childId'}'))['incidents']);

  static String _date(DateTime date) =>
      '${date.year.toString().padLeft(4, '0')}-${date.month.toString().padLeft(2, '0')}-${date.day.toString().padLeft(2, '0')}';

  static List<Map<String, dynamic>> _maps(dynamic raw) => (raw as List<dynamic>? ?? const [])
      .whereType<Map<String, dynamic>>()
      .toList();

  Future<Map<String, dynamic>> _request(String method, String path, [Map<String, dynamic>? payload]) async {
    try {
      final token = await _tokenStore.read();
      if (token == null || token.isEmpty) throw const AuthApiException('Please log in again.');
      final uri = Uri.parse('$baseUrl$path');
      final headers = {'Accept': 'application/json', 'Authorization': 'Bearer $token'};
      final bodyHeaders = {...headers, 'Content-Type': 'application/json'};
      final response = switch (method) {
        'POST' => await _client.post(uri, headers: bodyHeaders, body: jsonEncode(payload)).timeout(const Duration(seconds: 15)),
        'PUT' => await _client.put(uri, headers: bodyHeaders, body: jsonEncode(payload)).timeout(const Duration(seconds: 15)),
        'PATCH' => await _client.patch(uri, headers: bodyHeaders, body: jsonEncode(payload)).timeout(const Duration(seconds: 15)),
        'DELETE' => await _client.delete(uri, headers: headers).timeout(const Duration(seconds: 15)),
        _ => await _client.get(uri, headers: headers).timeout(const Duration(seconds: 15)),
      };
      final dynamic parsed = response.body.isEmpty ? <String, dynamic>{} : jsonDecode(response.body);
      if (parsed is! Map<String, dynamic>) {
        throw const AuthApiException('Something went wrong. Please try again.');
      }
      final decoded = parsed;
      if (response.statusCode < 200 || response.statusCode >= 300) {
        final detail = decoded['detail'];
        throw AuthApiException(
          response.statusCode >= 500
              ? 'Something went wrong. Please try again.'
              : detail is String && _isFamilyFriendlyDetail(detail)
                  ? detail
                  : 'Unable to load children and routines.',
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
