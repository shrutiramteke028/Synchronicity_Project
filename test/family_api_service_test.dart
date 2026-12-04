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

  test('validates an invitation without sending an auth header', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.url.path, '/family/invitations/secure-code');
        expect(request.headers['authorization'], isNull);
        return http.Response(
          jsonEncode({
            'family': {'id': 12, 'name': 'Validated Family', 'creator_id': 7},
          }),
          200,
        );
      }),
    );

    final family = await service.validateInvitation('secure-code');

    expect(family.id, 12);
    expect(family.name, 'Validated Family');
  });

  test('submits a pending join request and reloads it from the backend', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.headers['authorization'], 'Bearer test-token');
        if (request.url.path == '/family/join-requests') {
          expect(jsonDecode(request.body), {'invitation_code': 'secure-code'});
          return http.Response(
            jsonEncode({
              'id': 8,
              'family': {'id': 12, 'name': 'Validated Family', 'creator_id': 7},
              'status': 'PENDING',
              'created_at': '2026-09-26T12:00:00Z',
            }),
            201,
          );
        }
        expect(request.url.path, '/family/join-request/me');
        return http.Response(
          jsonEncode({
            'has_request': true,
            'request': {
              'id': 8,
              'family': {'id': 12, 'name': 'Validated Family', 'creator_id': 7},
              'status': 'PENDING',
              'created_at': '2026-09-26T12:00:00Z',
            },
          }),
          200,
        );
      }),
    );

    final created = await service.submitJoinRequest('secure-code');
    expect(created.status, JoinRequestStatus.pending);
    final persisted = await service.getMyJoinRequest();
    expect(persisted.request?.id, 8);
    expect(persisted.request?.family.name, 'Validated Family');
  });

  test('calls admin request and member management endpoints', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.headers['authorization'], 'Bearer test-token');
        if (request.url.path == '/family/join-requests') {
          return http.Response(jsonEncode({'requests': [
            {
              'id': 4,
              'family': {'id': 12, 'name': 'Validated Family', 'creator_id': 7},
              'user_id': 22,
              'user_name': 'Member',
              'user_email': 'member@example.com',
              'status': 'PENDING',
              'created_at': '2026-09-26T12:00:00Z',
            },
          ]}), 200);
        }
        if (request.url.path == '/family/join-requests/4/accept') {
          return http.Response(jsonEncode({
            'id': 4,
            'family': {'id': 12, 'name': 'Validated Family', 'creator_id': 7},
            'user_id': 22,
            'user_name': 'Member',
            'user_email': 'member@example.com',
            'status': 'APPROVED',
            'created_at': '2026-09-26T12:00:00Z',
          }), 200);
        }
        if (request.url.path == '/family/join-requests/4/reject') {
          return http.Response(jsonEncode({
            'id': 4,
            'family': {'id': 12, 'name': 'Validated Family', 'creator_id': 7},
            'user_id': 22,
            'user_name': 'Member',
            'user_email': 'member@example.com',
            'status': 'REJECTED',
            'created_at': '2026-09-26T12:00:00Z',
          }), 200);
        }
        expect(request.method, 'DELETE');
        expect(request.url.path, '/family/members/22');
        return http.Response(jsonEncode({
          'id': 3,
          'user_id': 22,
          'name': 'Member',
          'email': 'member@example.com',
          'role': 'MEMBER',
          'joined_at': '2026-09-26T12:00:00Z',
        }), 200);
      }),
    );

    final pending = await service.getPendingJoinRequests();
    expect(pending.requests.single.userName, 'Member');
    expect((await service.acceptJoinRequest(4)).status, JoinRequestStatus.approved);
    expect((await service.rejectJoinRequest(4)).status, JoinRequestStatus.rejected);
    expect((await service.removeFamilyMember(22)).userId, 22);
  });

  test('loads and updates persisted availability and family member status', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.headers['authorization'], 'Bearer test-token');
        if (request.url.path == '/availability/me' && request.method == 'GET') {
          return http.Response(jsonEncode({
            'home_timezone': 'Asia/Kolkata',
            'current_timezone': 'Africa/Nairobi',
            'availability': 'BUSY',
            'timezone_setup_completed': false,
          }), 200);
        }
        if (request.url.path == '/availability/me' && request.method == 'PATCH') {
          expect(jsonDecode(request.body), {
            'current_timezone': 'Europe/London',
            'availability': 'MAYBE',
          });
          return http.Response(jsonEncode({
            'home_timezone': 'Asia/Kolkata',
            'current_timezone': 'Europe/London',
            'availability': 'MAYBE',
            'timezone_setup_completed': true,
          }), 200);
        }
        expect(request.url.path, '/family/members');
        return http.Response(jsonEncode({
          'family': {'id': 12, 'name': 'Validated Family', 'creator_id': 7},
          'members': [
            {
              'id': 3,
              'user_id': 22,
              'name': 'Member',
              'email': 'member@example.com',
              'role': 'MEMBER',
              'joined_at': '2026-09-26T12:00:00Z',
              'current_timezone': 'Europe/London',
              'availability': 'MAYBE',
            },
          ],
        }), 200);
      }),
    );

    final loaded = await service.getMyAvailability();
    expect(loaded.currentTimezone, 'Africa/Nairobi');
    expect(loaded.availability, AvailabilityStatus.busy);
    expect(loaded.timezoneSetupCompleted, isFalse);
    final updated = await service.updateMyAvailability(
      currentTimezone: 'Europe/London',
      availability: AvailabilityStatus.maybe,
    );
    expect(updated.availability, AvailabilityStatus.maybe);
    expect(updated.timezoneSetupCompleted, isTrue);
    final members = await service.getFamilyMembers();
    expect(members.members.single.currentTimezone, 'Europe/London');
    expect(members.members.single.availability, AvailabilityStatus.maybe);
  });

  test('calls optional calendar and emergency endpoints without exposing tokens', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.headers['authorization'], 'Bearer test-token');
        if (request.url.path == '/calendar/status') {
          return http.Response(jsonEncode({'connected': false}), 200);
        }
        if (request.url.path == '/calendar/connect') {
          return http.Response(jsonEncode({'authorization_url': 'https://accounts.google.com/oauth'}), 200);
        }
        if (request.url.path == '/calendar/free-busy') {
          return http.Response(jsonEncode({
            'connected': true,
            'timezone': 'Asia/Kolkata',
            'time_min': '2026-10-05T00:00:00Z',
            'time_max': '2026-10-12T00:00:00Z',
            'busy_intervals': [
              {'start': '2026-10-05T09:00:00Z', 'end': '2026-10-05T10:00:00Z'},
            ],
          }), 200);
        }
        if (request.url.path == '/calendar/emergency' && request.method == 'GET') {
          return http.Response(jsonEncode({'emergency_busy': false}), 200);
        }
        if (request.url.path == '/calendar/emergency' && request.method == 'PATCH') {
          expect(jsonDecode(request.body), {'emergency_busy': true});
          return http.Response(jsonEncode({'emergency_busy': true}), 200);
        }
        expect(request.url.path, '/calendar/disconnect');
        return http.Response(jsonEncode({'connected': false}), 200);
      }),
    );

    expect((await service.getCalendarStatus()).connected, isFalse);
    expect(await service.startCalendarConnect(), startsWith('https://accounts.google.com/'));
    final freeBusy = await service.getFreeBusy();
    expect(freeBusy.connected, isTrue);
    expect(freeBusy.busyIntervals.single.start.hour, 9);
    expect((await service.getEmergencyStatus()).emergencyBusy, isFalse);
    expect((await service.updateEmergencyStatus(true)).emergencyBusy, isTrue);
    expect((await service.disconnectCalendar()).connected, isFalse);
  });

  test('parses conservative family common-availability results', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.url.path, '/calendar/family-common-availability');
        return http.Response(jsonEncode({
          'complete': true,
          'time_min': '2026-10-05T08:00:00Z',
          'time_max': '2026-10-05T12:00:00Z',
          'common_free_intervals': [
            {'start': '2026-10-05T10:00:00Z', 'end': '2026-10-05T12:00:00Z'},
          ],
        }), 200);
      }),
    );

    final result = await service.getFamilyCommonAvailability();
    expect(result.complete, isTrue);
    expect(result.commonFreeIntervals.single.start.hour, 10);
  });

  test('parses ranked Harmony recommendations and explainable scoring', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.url.path, '/harmony/recommendations');
        return http.Response(jsonEncode({
          'complete': true,
          'time_min': '2026-11-09T00:00:00Z',
          'time_max': '2026-11-10T00:00:00Z',
          'unavailable_reason': null,
          'policy': {
            'coverage': 45,
            'availability_quality': 15,
            'sleep_fit': 20,
            'timezone_convenience': 10,
            'duration': 10,
          },
          'candidates': [
            {
              'start': '2026-11-09T10:00:00Z',
              'end': '2026-11-09T11:00:00Z',
              'timezones': ['UTC', 'Europe/London'],
              'harmony_score': 92.5,
              'available_members': 2,
              'total_members': 2,
              'conflicts': [],
              'explanation': ['All family members are free', 'No calendar conflicts'],
            },
          ],
        }), 200);
      }),
    );

    final result = await service.getHarmonyRecommendations();
    expect(result.complete, isTrue);
    expect(result.candidates.single.harmonyScore, 92.5);
    expect(result.candidates.single.explanation, contains('No calendar conflicts'));
    expect(result.policy['coverage'], 45);
  });

  test('saves and reads overnight sleep preferences', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.url.path, '/availability/me');
        expect(request.method, 'PATCH');
        expect(jsonDecode(request.body), {
          'sleep_start_minutes': 1380,
          'sleep_end_minutes': 420,
        });
        return http.Response(jsonEncode({
          'home_timezone': 'Asia/Kolkata',
          'current_timezone': 'America/New_York',
          'availability': 'AVAILABLE',
          'timezone_setup_completed': true,
          'sleep_start_minutes': 1380,
          'sleep_end_minutes': 420,
        }), 200);
      }),
    );

    final result = await service.updateMyAvailability(
      sleepStartMinutes: 1380,
      sleepEndMinutes: 420,
    );
    expect(result.sleepStartMinutes, 1380);
    expect(result.sleepEndMinutes, 420);
  });

  test('parses AI availability predictions and cold-start metadata', () async {
    final service = FamilyApiService(
      baseUrl: 'http://test',
      tokenStore: MemoryTokenStore(),
      client: FakeFamilyClient((request) {
        expect(request.url.path, '/predictions/family');
        return http.Response(jsonEncode({
          'time_min': '2026-11-10T10:00:00Z',
          'time_max': '2026-11-10T11:00:00Z',
          'cold_start': false,
          'model_message': 'Chronological holdout evaluation completed.',
          'predictions': [
            {
              'user_id': 7,
              'interval_start': '2026-11-10T10:00:00Z',
              'interval_end': '2026-11-10T10:30:00Z',
              'predicted_status': 'AVAILABLE',
              'probability': 0.8,
              'confidence': 0.8,
              'prediction_source': 'historical_pattern_model',
              'is_confirmed': false,
              'is_prediction': true,
              'explanation': ['Comparable local weekday/hour observations were available.'],
              'calendar_conflict': false,
              'sleep_conflict': false,
              'emergency_busy': false,
            },
          ],
        }), 200);
      }),
    );

    final result = await service.getFamilyPredictions();
    expect(result.coldStart, isFalse);
    expect(result.predictions.single.predictedStatus, 'AVAILABLE');
    expect(result.predictions.single.confidence, 0.8);
    expect(result.predictions.single.isPrediction, isTrue);
  });
}
