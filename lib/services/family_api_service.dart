import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../models/app_models.dart';
import 'auth_api_service.dart';

class FamilyMembership {
  const FamilyMembership({this.family, this.role, this.invitation});

  final Family? family;
  final UserRole? role;
  final InvitationDetails? invitation;

  bool get hasFamily => family != null;

  factory FamilyMembership.fromJson(Map<String, dynamic> json) {
    final familyJson = json['family'];
    return FamilyMembership(
      family: familyJson is Map<String, dynamic>
          ? Family(
              id: familyJson['id'] as int?,
              name: familyJson['name'] as String,
              invitationLink: '',
              creatorId: familyJson['creator_id'] as int?,
            )
          : null,
      role: _parseRole(json['role'] as String?),
      invitation: json['invitation'] is Map<String, dynamic>
          ? _invitationFromJson(json['invitation'] as Map<String, dynamic>)
          : null,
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

class JoinRequestLookup {
  const JoinRequestLookup({this.request});

  final JoinRequest? request;
  bool get hasRequest => request != null;
}

class AdminJoinRequestLookup {
  const AdminJoinRequestLookup(this.requests);

  final List<AdminJoinRequest> requests;
}

class FamilyMembersLookup {
  const FamilyMembersLookup({required this.family, required this.members});

  final Family family;
  final List<BackendFamilyMember> members;
}

class AvailabilityLookup {
  const AvailabilityLookup({
    required this.homeTimezone,
    required this.currentTimezone,
    required this.availability,
    required this.timezoneSetupCompleted,
    this.sleepStartMinutes,
    this.sleepEndMinutes,
  });

  final String homeTimezone;
  final String currentTimezone;
  final AvailabilityStatus availability;
  final bool timezoneSetupCompleted;
  final int? sleepStartMinutes;
  final int? sleepEndMinutes;
}

InvitationDetails _invitationFromJson(Map<String, dynamic> json) {
  return InvitationDetails(
    familyId: json['family_id'] as int,
    code: json['code'] as String,
    link: json['link'] as String,
  );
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

  Future<IndianFestivalDay> getIndianFestivalsToday() async {
    final response = await _request('GET', '/family/indian-events/today');
    return IndianFestivalDay.fromJson(response);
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
        invitationLink: (response['invitation'] as Map<String, dynamic>?)?['link'] as String? ?? '',
        creatorId: familyJson['creator_id'] as int?,
      ),
      role: FamilyMembership._parseRole(role),
      invitation: response['invitation'] is Map<String, dynamic>
          ? _invitationFromJson(response['invitation'] as Map<String, dynamic>)
          : null,
    );
  }

  Future<InvitationDetails> getMyInvitation() async {
    final response = await _request('GET', '/family/invitations/me');
    return _invitationFromJson(response);
  }

  Future<Family> validateInvitation(String code) async {
    final response = await _request(
      'GET',
      '/family/invitations/${Uri.encodeComponent(code.trim())}',
      authenticated: false,
    );
    return _familyFromJson(response['family'] as Map<String, dynamic>);
  }

  Future<JoinRequest> submitJoinRequest(String invitationCode) async {
    final response = await _request(
      'POST',
      '/family/join-requests',
      payload: {'invitation_code': invitationCode},
    );
    return _joinRequestFromJson(response);
  }

  Future<JoinRequestLookup> getMyJoinRequest() async {
    final response = await _request('GET', '/family/join-request/me');
    final requestJson = response['request'];
    return JoinRequestLookup(
      request: requestJson is Map<String, dynamic>
          ? _joinRequestFromJson(requestJson)
          : null,
    );
  }

  Future<AdminJoinRequestLookup> getPendingJoinRequests() async {
    final response = await _request('GET', '/family/join-requests');
    final requests = (response['requests'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(_adminJoinRequestFromJson)
        .toList();
    return AdminJoinRequestLookup(requests);
  }

  Future<AdminJoinRequest> acceptJoinRequest(int requestId) async {
    final response = await _request(
      'POST',
      '/family/join-requests/$requestId/accept',
    );
    return _adminJoinRequestFromJson(response);
  }

  Future<AdminJoinRequest> rejectJoinRequest(int requestId) async {
    final response = await _request(
      'POST',
      '/family/join-requests/$requestId/reject',
    );
    return _adminJoinRequestFromJson(response);
  }

  Future<FamilyMembersLookup> getFamilyMembers() async {
    final response = await _request('GET', '/family/members');
    final family = _familyFromJson(response['family'] as Map<String, dynamic>);
    final members = (response['members'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(_memberFromJson)
        .toList();
    return FamilyMembersLookup(family: family, members: members);
  }

  Future<BackendFamilyMember> removeFamilyMember(int userId) async {
    final response = await _request('DELETE', '/family/members/$userId');
    return _memberFromJson(response);
  }

  Future<AvailabilityLookup> getMyAvailability() async {
    final response = await _request('GET', '/availability/me');
    return _availabilityFromJson(response);
  }

  Future<AvailabilityLookup> updateMyAvailability({
    String? currentTimezone,
    String? homeTimezone,
    AvailabilityStatus? availability,
    int? sleepStartMinutes,
    int? sleepEndMinutes,
  }) async {
    final payload = <String, dynamic>{};
    if (currentTimezone != null) payload['current_timezone'] = currentTimezone;
    if (homeTimezone != null) payload['home_timezone'] = homeTimezone;
    if (availability != null) {
      payload['availability'] = _availabilityValue(availability);
    }
    if (sleepStartMinutes != null) payload['sleep_start_minutes'] = sleepStartMinutes;
    if (sleepEndMinutes != null) payload['sleep_end_minutes'] = sleepEndMinutes;
    final response = await _request(
      'PATCH',
      '/availability/me',
      payload: payload,
    );
    return _availabilityFromJson(response);
  }
  Future<CalendarConnectionStatus> getCalendarStatus() async {
    final response = await _request('GET', '/calendar/status');
    return CalendarConnectionStatus(
      connected: response['connected'] as bool? ?? false,
      accountIdentifier: response['account_identifier'] as String?,
    );
  }
  Future<String> startCalendarConnect() async {
    final response = await _request('POST', '/calendar/connect');
    return response['authorization_url'] as String;
  }
  Future<CalendarConnectionStatus> disconnectCalendar() async {
    final response = await _request('POST', '/calendar/disconnect');
    return CalendarConnectionStatus(
      connected: response['connected'] as bool? ?? false,
      accountIdentifier: response['account_identifier'] as String?,
    );
  }
  Future<FreeBusyResult> getFreeBusy({DateTime? timeMin, DateTime? timeMax}) async {
    var path = '/calendar/free-busy';
    final query = <String, String>{};
    if (timeMin != null) query['time_min'] = timeMin.toUtc().toIso8601String();
    if (timeMax != null) query['time_max'] = timeMax.toUtc().toIso8601String();
    if (query.isNotEmpty) path = '$path?${Uri(queryParameters: query).query}';
    final response = await _request('GET', path);
    return FreeBusyResult(
      connected: response['connected'] as bool? ?? false,
      timezone: response['timezone'] as String? ?? 'UTC',
      timeMin: DateTime.parse(response['time_min'] as String),
      timeMax: DateTime.parse(response['time_max'] as String),
      unavailableReason: response['unavailable_reason'] as String?,
      busyIntervals: (response['busy_intervals'] as List<dynamic>? ?? const [])
          .whereType<Map<String, dynamic>>()
          .map((item) => BusyInterval(
                start: DateTime.parse(item['start'] as String),
                end: DateTime.parse(item['end'] as String),
              ))
          .toList(),
    );
  }
  Future<CommonAvailabilityResult> getFamilyCommonAvailability({
    DateTime? timeMin,
    DateTime? timeMax,
  }) async {
    var path = '/calendar/family-common-availability';
    final query = <String, String>{};
    if (timeMin != null) query['time_min'] = timeMin.toUtc().toIso8601String();
    if (timeMax != null) query['time_max'] = timeMax.toUtc().toIso8601String();
    if (query.isNotEmpty) path = '$path?${Uri(queryParameters: query).query}';
    final response = await _request('GET', path);
    return CommonAvailabilityResult(
      complete: response['complete'] as bool? ?? false,
      timeMin: DateTime.parse(response['time_min'] as String),
      timeMax: DateTime.parse(response['time_max'] as String),
      unavailableReason: response['unavailable_reason'] as String?,
      commonFreeIntervals: (response['common_free_intervals'] as List<dynamic>? ?? const [])
          .whereType<Map<String, dynamic>>()
          .map((item) => BusyInterval(
                start: DateTime.parse(item['start'] as String),
                end: DateTime.parse(item['end'] as String),
              ))
          .toList(),
    );
  }

  Future<HarmonyRecommendationsResult> getHarmonyRecommendations({
    DateTime? timeMin,
    DateTime? timeMax,
  }) async {
    var path = '/harmony/recommendations';
    final query = <String, String>{};
    if (timeMin != null) query['time_min'] = timeMin.toUtc().toIso8601String();
    if (timeMax != null) query['time_max'] = timeMax.toUtc().toIso8601String();
    if (query.isNotEmpty) path = '$path?${Uri(queryParameters: query).query}';
    final response = await _request('GET', path);
    final candidates = (response['candidates'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(
          (item) => HarmonyCandidate(
            start: DateTime.parse(item['start'] as String),
            end: DateTime.parse(item['end'] as String),
            timezones: (item['timezones'] as List<dynamic>? ?? const []).whereType<String>().toList(),
            harmonyScore: (item['harmony_score'] as num).toDouble(),
            availableMembers: item['available_members'] as int,
            totalMembers: item['total_members'] as int,
            conflicts: (item['conflicts'] as List<dynamic>? ?? const []).whereType<String>().toList(),
            explanation: (item['explanation'] as List<dynamic>? ?? const []).whereType<String>().toList(),
            predictionSummary: (item['prediction_summary'] as List<dynamic>? ?? const []).whereType<String>().toList(),
          ),
        )
        .toList();
    return HarmonyRecommendationsResult(
      complete: response['complete'] as bool? ?? false,
      timeMin: DateTime.parse(response['time_min'] as String),
      timeMax: DateTime.parse(response['time_max'] as String),
      candidates: candidates,
      unavailableReason: response['unavailable_reason'] as String?,
      policy: (response['policy'] as Map<String, dynamic>? ?? const {}).map(
        (key, value) => MapEntry(key, (value as num).toInt()),
      ),
    );
  }

  Future<HarmonyRunResult> createHarmonyRun({DateTime? timeMin, DateTime? timeMax}) async {
    var path = '/harmony/runs';
    final query = <String, String>{};
    if (timeMin != null) query['time_min'] = timeMin.toUtc().toIso8601String();
    if (timeMax != null) query['time_max'] = timeMax.toUtc().toIso8601String();
    if (query.isNotEmpty) path = '$path?${Uri(queryParameters: query).query}';
    return _harmonyRunFromJson(await _request('POST', path));
  }

  Future<SchedulingProposalSummary> createSchedulingProposal({required int runId, required int recommendationId}) async {
    return _proposalFromJson(await _request('POST', '/harmony/runs/$runId/proposals', payload: {'recommendation_id': recommendationId}));
  }

  Future<List<SchedulingProposalSummary>> getSchedulingProposals() async {
    final response = await _request('GET', '/harmony/proposals?format=object');
    return (response['items'] as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>().map(_proposalFromJson).toList();
  }

  Future<SchedulingProposalSummary> respondToSchedulingProposal({required int proposalId, required String response, String? reason, DateTime? preferredTime}) async {
    return _proposalFromJson(await _request('POST', '/harmony/proposals/$proposalId/respond', payload: {'response': response, if (reason != null) 'reason': reason, if (preferredTime != null) 'preferred_time': preferredTime.toUtc().toIso8601String()}));
  }

  Future<SchedulingProposalSummary> confirmSchedulingProposal(int proposalId) async {
    return _proposalFromJson(await _request('POST', '/harmony/proposals/$proposalId/confirm'));
  }

  Future<SchedulingProposalSummary> cancelSchedulingProposal(int proposalId) async {
    return _proposalFromJson(await _request('POST', '/harmony/proposals/$proposalId/cancel'));
  }

  Future<FamilyCallJoinResult> startFamilyCall() async {
    return _callJoinFromJson(await _request('POST', '/calls/start'));
  }

  Future<FamilyCallJoinResult> joinFamilyCall(int callId) async {
    return _callJoinFromJson(await _request('POST', '/calls/$callId/join'));
  }

  Future<FamilyCall?> getActiveFamilyCall() async {
    final response = await _request('GET', '/calls/active');
    final call = response['call'];
    return call is Map<String, dynamic> ? _callFromJson(call) : null;
  }

  Future<void> declineFamilyCall(int callId) async {
    await _request('POST', '/calls/$callId/decline');
  }

  Future<void> markFamilyCallMissed(int callId) async {
    await _request('POST', '/calls/$callId/missed');
  }

  Future<void> cancelFamilyCall(int callId) async {
    await _request('POST', '/calls/$callId/cancel');
  }

  Future<FamilyCall> leaveFamilyCall(int callId) async {
    return _callFromJson(await _request('POST', '/calls/$callId/leave'));
  }

  Future<LocationShareStatus> startLocationSharing() async {
    return _locationStatusFromJson(await _request('POST', '/location-sharing/start'));
  }

  Future<LocationShareStatus> stopLocationSharing() async {
    return _locationStatusFromJson(await _request('POST', '/location-sharing/stop'));
  }

  Future<LocationShareStatus> updateLocation({required double latitude, required double longitude}) async {
    return _locationStatusFromJson(await _request(
      'POST',
      '/location-sharing/update',
      payload: {'latitude': latitude, 'longitude': longitude},
    ));
  }

  Future<LocationShareStatus> getLocationSharingStatus() async {
    return _locationStatusFromJson(await _request('GET', '/location-sharing/status'));
  }

  Future<FamilyLocationsResult> getFamilyLocations() async {
    final response = await _request('GET', '/location-sharing/family');
    return FamilyLocationsResult(
      staleAfterSeconds: response['stale_after_seconds'] as int? ?? 120,
      locations: (response['locations'] as List<dynamic>? ?? const [])
          .whereType<Map<String, dynamic>>()
          .map((item) => FamilyLocation(
                userId: item['user_id'] as int,
                name: item['name'] as String,
                latitude: (item['latitude'] as num?)?.toDouble(),
                longitude: (item['longitude'] as num?)?.toDouble(),
                lastUpdated: DateTime.parse(item['last_updated'] as String),
                isStale: item['is_stale'] as bool? ?? false,
              ))
          .toList(),
    );
  }

  Future<LocationTimezoneResult> detectLocationTimezone({required double latitude, required double longitude}) async {
    final response = await _request(
      'POST',
      '/location-sharing/timezone',
      payload: {'latitude': latitude, 'longitude': longitude},
    );
    return LocationTimezoneResult(
      timezone: response['timezone'] as String,
      localTime: DateTime.parse(response['local_time'] as String),
      changed: response['changed'] as bool? ?? false,
    );
  }

  HarmonyRunResult _harmonyRunFromJson(Map<String, dynamic> json) {
    return HarmonyRunResult(
      runId: json['run_id'] as int,
      recommendations: (json['recommendations'] as List<dynamic>? ?? const []).whereType<Map<String, dynamic>>().map(_recommendationRecordFromJson).toList(),
    );
  }

  HarmonyRecommendationRecord _recommendationRecordFromJson(Map<String, dynamic> json) {
    return HarmonyRecommendationRecord(
      id: json['id'] as int,
      familyId: json['family_id'] as int,
      start: DateTime.parse(json['start'] as String),
      end: DateTime.parse(json['end'] as String),
      harmonyScore: (json['harmony_score'] as num).toDouble(),
    );
  }

  SchedulingProposalSummary _proposalFromJson(Map<String, dynamic> json) {
    final responses = <int, String>{};
    for (final item in (json['responses'] as List<dynamic>? ?? const [])) {
      if (item is Map<String, dynamic>) responses[item['user_id'] as int] = item['response'] as String;
    }
    return SchedulingProposalSummary(
      id: json['id'] as int,
      status: json['status'] as String,
      recommendation: _recommendationRecordFromJson(json['recommendation'] as Map<String, dynamic>),
      responses: responses,
      invalidReason: json['invalid_reason'] as String?,
    );
  }

  FamilyCallJoinResult _callJoinFromJson(Map<String, dynamic> json) {
    return FamilyCallJoinResult(
      call: _callFromJson(json['call'] as Map<String, dynamic>),
      livekitUrl: json['livekit_url'] as String,
      livekitToken: json['livekit_token'] as String,
      tokenExpiresAt: DateTime.parse(json['token_expires_at'] as String),
    );
  }

  FamilyCall _callFromJson(Map<String, dynamic> json) {
    return FamilyCall(
      id: json['id'] as int,
      familyId: json['family_id'] as int,
      initiatedBy: json['initiated_by'] as int,
      status: json['status'] as String,
      startedAt: DateTime.parse(json['started_at'] as String),
      endedAt: json['ended_at'] == null ? null : DateTime.parse(json['ended_at'] as String),
      roomExpiresAt: DateTime.parse(json['room_expires_at'] as String),
      participants: (json['participants'] as List<dynamic>? ?? const [])
          .whereType<Map<String, dynamic>>()
          .map((item) => FamilyCallParticipant(
                userId: item['user_id'] as int,
                joinedAt: DateTime.parse(item['joined_at'] as String),
                leftAt: item['left_at'] == null ? null : DateTime.parse(item['left_at'] as String),
              ))
          .toList(),
    );
  }

  LocationShareStatus _locationStatusFromJson(Map<String, dynamic> json) {
    return LocationShareStatus(
      isSharing: json['is_sharing'] as bool? ?? false,
      lastUpdated: json['last_updated'] == null ? null : DateTime.tryParse(json['last_updated'] as String),
      latitude: (json['latitude'] as num?)?.toDouble(),
      longitude: (json['longitude'] as num?)?.toDouble(),
    );
  }

  Future<PredictionResult> getFamilyPredictions({
    DateTime? timeMin,
    DateTime? timeMax,
  }) async {
    var path = '/predictions/family';
    final query = <String, String>{};
    if (timeMin != null) query['time_min'] = timeMin.toUtc().toIso8601String();
    if (timeMax != null) query['time_max'] = timeMax.toUtc().toIso8601String();
    if (query.isNotEmpty) path = '$path?${Uri(queryParameters: query).query}';
    final response = await _request('GET', path);
    final predictions = (response['predictions'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(
          (item) => AvailabilityPrediction(
            userId: item['user_id'] as int,
            intervalStart: DateTime.parse(item['interval_start'] as String),
            intervalEnd: DateTime.parse(item['interval_end'] as String),
            predictedStatus: item['predicted_status'] as String,
            probability: (item['probability'] as num).toDouble(),
            confidence: (item['confidence'] as num).toDouble(),
            predictionSource: item['prediction_source'] as String,
            isConfirmed: item['is_confirmed'] as bool,
            isPrediction: item['is_prediction'] as bool,
            explanation: (item['explanation'] as List<dynamic>? ?? const []).whereType<String>().toList(),
            calendarConflict: item['calendar_conflict'] as bool? ?? false,
            sleepConflict: item['sleep_conflict'] as bool? ?? false,
            emergencyBusy: item['emergency_busy'] as bool? ?? false,
          ),
        )
        .toList();
    return PredictionResult(
      timeMin: DateTime.parse(response['time_min'] as String),
      timeMax: DateTime.parse(response['time_max'] as String),
      predictions: predictions,
      coldStart: response['cold_start'] as bool? ?? false,
      modelMessage: response['model_message'] as String? ?? '',
    );
  }

  Future<EmergencyStatus> getEmergencyStatus() async {
    final response = await _request('GET', '/calendar/emergency');
    return EmergencyStatus(emergencyBusy: response['emergency_busy'] as bool? ?? false);
  }
  Future<EmergencyStatus> updateEmergencyStatus(bool emergencyBusy) async {
    final response = await _request(
      'PATCH',
      '/calendar/emergency',
      payload: {'emergency_busy': emergencyBusy},
    );
    return EmergencyStatus(emergencyBusy: response['emergency_busy'] as bool? ?? false);
  }

  Future<void> registerNotificationDevice({required String token, required String platform}) async {
    await _request('POST', '/notifications/register-device', payload: {
      'device_token': token,
      'device_platform': platform,
    });
  }

  Future<void> unregisterNotificationDevice(String token) async {
    await _request('DELETE', '/notifications/unregister-device', payload: {'device_token': token});
  }

  Future<NotificationPreferences> getNotificationPreferences() async {
    final response = await _request('GET', '/notifications/preferences');
    return _notificationPreferencesFromJson(response);
  }

  Future<NotificationPreferences> updateNotificationPreferences(Map<String, bool> values) async {
    final response = await _request('PATCH', '/notifications/preferences', payload: values);
    return _notificationPreferencesFromJson(response);
  }

  Future<List<NotificationHistoryItem>> getNotificationHistory() async {
    final response = await _request('GET', '/notifications/history?format=object');
    return (response['items'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(_notificationHistoryFromJson)
        .toList();
  }

  Future<NotificationHistoryItem> markNotificationRead(int notificationId) async {
    final response = await _request('POST', '/notifications/history/$notificationId/read');
    return _notificationHistoryFromJson(response);
  }

  NotificationPreferences _notificationPreferencesFromJson(Map<String, dynamic> json) {
    return NotificationPreferences(
      availabilityUpdates: json['availability_updates'] as bool? ?? true,
      emergencyBusyAlerts: json['emergency_busy_alerts'] as bool? ?? true,
      familyInvitations: json['family_invitations'] as bool? ?? true,
      familyMembershipUpdates: json['family_membership_updates'] as bool? ?? true,
      aiPredictionSuggestions: json['ai_prediction_suggestions'] as bool? ?? false,
      locationSharingUpdates: json['location_sharing_updates'] as bool? ?? true,
    );
  }

  NotificationHistoryItem _notificationHistoryFromJson(Map<String, dynamic> json) {
    return NotificationHistoryItem(
      id: json['id'] as int,
      eventType: json['event_type'] as String,
      category: json['category'] as String,
      title: json['title'] as String,
      body: json['body'] as String,
      createdAt: DateTime.parse(json['created_at'] as String),
      isRead: json['is_read'] as bool? ?? false,
      entityId: json['entity_id'] as String?,
      deepLink: json['deep_link'] as String?,
      delivered: json['delivered'] as bool? ?? false,
    );
  }

  Family _familyFromJson(Map<String, dynamic> json) {
    return Family(
      id: json['id'] as int?,
      name: json['name'] as String,
      invitationLink: '',
      creatorId: json['creator_id'] as int?,
    );
  }

  JoinRequest _joinRequestFromJson(Map<String, dynamic> json) {
    final status = switch (json['status'] as String?) {
      'APPROVED' => JoinRequestStatus.approved,
      'REJECTED' => JoinRequestStatus.rejected,
      _ => JoinRequestStatus.pending,
    };
    return JoinRequest(
      id: json['id'] as int,
      family: _familyFromJson(json['family'] as Map<String, dynamic>),
      status: status,
      createdAt: DateTime.tryParse(json['created_at'] as String? ?? ''),
    );
  }

  AdminJoinRequest _adminJoinRequestFromJson(Map<String, dynamic> json) {
    final status = switch (json['status'] as String?) {
      'APPROVED' => JoinRequestStatus.approved,
      'REJECTED' => JoinRequestStatus.rejected,
      _ => JoinRequestStatus.pending,
    };
    return AdminJoinRequest(
      id: json['id'] as int,
      family: _familyFromJson(json['family'] as Map<String, dynamic>),
      userId: json['user_id'] as int,
      userName: json['user_name'] as String,
      userEmail: json['user_email'] as String,
      status: status,
      createdAt: DateTime.tryParse(json['created_at'] as String? ?? ''),
    );
  }

  BackendFamilyMember _memberFromJson(Map<String, dynamic> json) {
    final role = json['role'] == 'ADMIN' ? UserRole.admin : UserRole.member;
    return BackendFamilyMember(
      id: json['id'] as int,
      userId: json['user_id'] as int,
      name: json['name'] as String,
      email: json['email'] as String,
      role: role,
      currentTimezone: json['current_timezone'] as String? ?? 'UTC',
      availability: _parseAvailability(json['availability'] as String?),
      googleCalendarConnected: json['google_calendar_connected'] as bool? ?? false,
      emergencyBusy: json['emergency_busy'] as bool? ?? false,
      joinedAt: DateTime.tryParse(json['joined_at'] as String? ?? ''),
    );
  }

  AvailabilityLookup _availabilityFromJson(Map<String, dynamic> json) {
    return AvailabilityLookup(
      homeTimezone: json['home_timezone'] as String? ?? 'UTC',
      currentTimezone: json['current_timezone'] as String? ?? 'UTC',
      availability: _parseAvailability(json['availability'] as String?),
      timezoneSetupCompleted: json['timezone_setup_completed'] as bool? ?? false,
      sleepStartMinutes: json['sleep_start_minutes'] as int?,
      sleepEndMinutes: json['sleep_end_minutes'] as int?,
    );
  }

  AvailabilityStatus _parseAvailability(String? value) {
    switch (value) {
      case 'BUSY':
        return AvailabilityStatus.busy;
      case 'MAYBE':
        return AvailabilityStatus.maybe;
      default:
        return AvailabilityStatus.available;
    }
  }

  String _availabilityValue(AvailabilityStatus value) {
    switch (value) {
      case AvailabilityStatus.available:
        return 'AVAILABLE';
      case AvailabilityStatus.maybe:
        return 'MAYBE';
      case AvailabilityStatus.busy:
        return 'BUSY';
    }
  }

  Future<Map<String, dynamic>> _request(
    String method,
    String path, {
    Map<String, dynamic>? payload,
    bool authenticated = true,
  }) async {
    try {
      final uri = Uri.parse('$baseUrl$path');
      final headers = <String, String>{
        'Accept': 'application/json',
      };
      if (authenticated) {
        final token = await _tokenStore.read();
        if (token == null || token.isEmpty) {
          throw const AuthApiException('Please log in again.');
        }
        headers['Authorization'] = 'Bearer $token';
      }
      final response = method == 'POST'
          ? await _client
              .post(
                uri,
                headers: {...headers, 'Content-Type': 'application/json'},
                body: jsonEncode(payload),
              )
              .timeout(const Duration(seconds: 15))
          : method == 'PUT'
              ? await _client
                  .put(
                    uri,
                    headers: {...headers, 'Content-Type': 'application/json'},
                    body: jsonEncode(payload),
                  )
                  .timeout(const Duration(seconds: 15))
              : method == 'PATCH'
                  ? await _client
                      .patch(
                        uri,
                        headers: {...headers, 'Content-Type': 'application/json'},
                        body: jsonEncode(payload),
                      )
                      .timeout(const Duration(seconds: 15))
                  : method == 'DELETE'
                      ? await _client.delete(uri, headers: {...headers, 'Content-Type': 'application/json'}, body: jsonEncode(payload)).timeout(
                            const Duration(seconds: 15),
                          )
                      : await _client.get(uri, headers: headers).timeout(
                            const Duration(seconds: 15),
                          );

      final decoded = response.body.isEmpty
          ? <String, dynamic>{}
          : jsonDecode(response.body) as Map<String, dynamic>;
      if (response.statusCode < 200 || response.statusCode >= 300) {
        final detail = decoded['detail'];
        throw AuthApiException(
          response.statusCode >= 500
              ? 'Something went wrong. Please try again.'
              : detail is String && detail.isNotEmpty && _isFamilyFriendlyDetail(detail)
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
