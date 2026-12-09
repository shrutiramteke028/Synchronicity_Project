enum UserRole { member, admin }
enum JoinRequestStatus { pending, approved, rejected }
enum AvailabilityStatus { available, maybe, busy }

class FamilyMember {
  const FamilyMember({required this.name, required this.time, required this.status, this.detail});
  final String name;
  final String time;
  final String status;
  final String? detail;
}

class Family {
  const Family({
    required this.name,
    required this.invitationLink,
    this.id,
    this.creatorId,
  });
  final int? id;
  final String name;
  final String invitationLink;
  final int? creatorId;
}

class InvitationDetails {
  const InvitationDetails({
    required this.familyId,
    required this.code,
    required this.link,
  });

  final int familyId;
  final String code;
  final String link;
}

class JoinRequest {
  const JoinRequest({
    required this.id,
    required this.family,
    required this.status,
    this.createdAt,
  });
  final int id;
  final Family family;
  final JoinRequestStatus status;
  final DateTime? createdAt;
}

class AdminJoinRequest {
  const AdminJoinRequest({
    required this.id,
    required this.family,
    required this.userId,
    required this.userName,
    required this.userEmail,
    required this.status,
    this.createdAt,
  });

  final int id;
  final Family family;
  final int userId;
  final String userName;
  final String userEmail;
  final JoinRequestStatus status;
  final DateTime? createdAt;
}

class BackendFamilyMember {
  const BackendFamilyMember({
    required this.id,
    required this.userId,
    required this.name,
    required this.email,
    required this.role,
    required this.currentTimezone,
    required this.availability,
    required this.googleCalendarConnected,
    required this.emergencyBusy,
    this.joinedAt,
  });

  final int id;
  final int userId;
  final String name;
  final String email;
  final UserRole role;
  final String currentTimezone;
  final AvailabilityStatus availability;
  final bool googleCalendarConnected;
  final bool emergencyBusy;
  final DateTime? joinedAt;

  BackendFamilyMember copyWith({
    String? name,
    String? currentTimezone,
    AvailabilityStatus? availability,
    bool? emergencyBusy,
  }) {
    return BackendFamilyMember(
      id: id,
      userId: userId,
      name: name ?? this.name,
      email: email,
      role: role,
      currentTimezone: currentTimezone ?? this.currentTimezone,
      availability: availability ?? this.availability,
      googleCalendarConnected: googleCalendarConnected,
      emergencyBusy: emergencyBusy ?? this.emergencyBusy,
      joinedAt: joinedAt,
    );
  }
}

class CalendarConnectionStatus {
  const CalendarConnectionStatus({required this.connected, this.accountIdentifier});
  final bool connected;
  final String? accountIdentifier;
}

class BusyInterval {
  const BusyInterval({required this.start, required this.end});
  final DateTime start;
  final DateTime end;
}

class FreeBusyResult {
  const FreeBusyResult({
    required this.connected,
    required this.timezone,
    required this.timeMin,
    required this.timeMax,
    required this.busyIntervals,
    this.unavailableReason,
  });
  final bool connected;
  final String timezone;
  final DateTime timeMin;
  final DateTime timeMax;
  final List<BusyInterval> busyIntervals;
  final String? unavailableReason;
}

class CommonAvailabilityResult {
  const CommonAvailabilityResult({
    required this.complete,
    required this.timeMin,
    required this.timeMax,
    required this.commonFreeIntervals,
    this.unavailableReason,
  });

  final bool complete;
  final DateTime timeMin;
  final DateTime timeMax;
  final List<BusyInterval> commonFreeIntervals;
  final String? unavailableReason;
}

class HarmonyCandidate {
  const HarmonyCandidate({
    required this.start,
    required this.end,
    required this.timezones,
    required this.harmonyScore,
    required this.availableMembers,
    required this.totalMembers,
    required this.conflicts,
    required this.explanation,
    this.predictionSummary = const [],
  });

  final DateTime start;
  final DateTime end;
  final List<String> timezones;
  final double harmonyScore;
  final int availableMembers;
  final int totalMembers;
  final List<String> conflicts;
  final List<String> explanation;
  final List<String> predictionSummary;
}

class HarmonyRecommendationsResult {
  const HarmonyRecommendationsResult({
    required this.complete,
    required this.timeMin,
    required this.timeMax,
    required this.candidates,
    required this.policy,
    this.unavailableReason,
  });

  final bool complete;
  final DateTime timeMin;
  final DateTime timeMax;
  final List<HarmonyCandidate> candidates;
  final Map<String, int> policy;
  final String? unavailableReason;
}

class HarmonyRecommendationRecord {
  const HarmonyRecommendationRecord({
    required this.id,
    required this.familyId,
    required this.start,
    required this.end,
    required this.harmonyScore,
  });

  final int id;
  final int familyId;
  final DateTime start;
  final DateTime end;
  final double harmonyScore;
}

class HarmonyRunResult {
  const HarmonyRunResult({required this.runId, required this.recommendations});

  final int runId;
  final List<HarmonyRecommendationRecord> recommendations;
}

class SchedulingProposalSummary {
  const SchedulingProposalSummary({
    required this.id,
    required this.status,
    required this.recommendation,
    required this.responses,
    this.invalidReason,
  });

  final int id;
  final String status;
  final HarmonyRecommendationRecord recommendation;
  final Map<int, String> responses;
  final String? invalidReason;
}

class FamilyCallParticipant {
  const FamilyCallParticipant({required this.userId, required this.joinedAt, this.leftAt});

  final int userId;
  final DateTime joinedAt;
  final DateTime? leftAt;
}

class FamilyCall {
  const FamilyCall({
    required this.id,
    required this.familyId,
    required this.initiatedBy,
    required this.status,
    required this.startedAt,
    required this.roomExpiresAt,
    required this.participants,
    this.endedAt,
  });

  final int id;
  final int familyId;
  final int initiatedBy;
  final String status;
  final DateTime startedAt;
  final DateTime roomExpiresAt;
  final DateTime? endedAt;
  final List<FamilyCallParticipant> participants;
}

class FamilyCallJoinResult {
  const FamilyCallJoinResult({required this.call, required this.livekitUrl, required this.livekitToken, required this.tokenExpiresAt});

  final FamilyCall call;
  final String livekitUrl;
  final String livekitToken;
  final DateTime tokenExpiresAt;
}

class LocationShareStatus {
  const LocationShareStatus({
    required this.isSharing,
    this.lastUpdated,
    this.latitude,
    this.longitude,
  });

  final bool isSharing;
  final DateTime? lastUpdated;
  final double? latitude;
  final double? longitude;
}

class FamilyLocation {
  const FamilyLocation({
    required this.userId,
    required this.name,
    required this.lastUpdated,
    required this.isStale,
    this.latitude,
    this.longitude,
  });

  final int userId;
  final String name;
  final double? latitude;
  final double? longitude;
  final DateTime lastUpdated;
  final bool isStale;

  bool get hasCoordinates => latitude != null && longitude != null && !isStale;
}

class FamilyLocationsResult {
  const FamilyLocationsResult({required this.locations, required this.staleAfterSeconds});

  final List<FamilyLocation> locations;
  final int staleAfterSeconds;
}

class LocationTimezoneResult {
  const LocationTimezoneResult({required this.timezone, required this.localTime, required this.changed});

  final String timezone;
  final DateTime localTime;
  final bool changed;
}

class EmergencyStatus {
  const EmergencyStatus({required this.emergencyBusy});
  final bool emergencyBusy;
}

class HarmonyRecommendation {
  const HarmonyRecommendation({required this.day, required this.time, required this.score});
  final String day;
  final String time;
  final int score;
}

class AvailabilityPrediction {
  const AvailabilityPrediction({
    required this.userId,
    required this.intervalStart,
    required this.intervalEnd,
    required this.predictedStatus,
    required this.probability,
    required this.confidence,
    required this.predictionSource,
    required this.isConfirmed,
    required this.isPrediction,
    required this.explanation,
    required this.calendarConflict,
    required this.sleepConflict,
    required this.emergencyBusy,
  });

  final int userId;
  final DateTime intervalStart;
  final DateTime intervalEnd;
  final String predictedStatus;
  final double probability;
  final double confidence;
  final String predictionSource;
  final bool isConfirmed;
  final bool isPrediction;
  final List<String> explanation;
  final bool calendarConflict;
  final bool sleepConflict;
  final bool emergencyBusy;
}

class PredictionResult {
  const PredictionResult({
    required this.timeMin,
    required this.timeMax,
    required this.predictions,
    required this.coldStart,
    required this.modelMessage,
  });

  final DateTime timeMin;
  final DateTime timeMax;
  final List<AvailabilityPrediction> predictions;
  final bool coldStart;
  final String modelMessage;
}

class NotificationPreferences {
  const NotificationPreferences({
    required this.availabilityUpdates,
    required this.emergencyBusyAlerts,
    required this.familyInvitations,
    required this.familyMembershipUpdates,
    required this.aiPredictionSuggestions,
    this.locationSharingUpdates = true,
  });

  final bool availabilityUpdates;
  final bool emergencyBusyAlerts;
  final bool familyInvitations;
  final bool familyMembershipUpdates;
  final bool aiPredictionSuggestions;
  final bool locationSharingUpdates;
}

class NotificationDeepLink {
  const NotificationDeepLink({required this.destination, this.familyId, this.invitationCode, this.callId});

  final String destination;
  final int? familyId;
  final String? invitationCode;
  final int? callId;
}

class NotificationHistoryItem {
  const NotificationHistoryItem({
    required this.id,
    required this.eventType,
    required this.category,
    required this.title,
    required this.body,
    required this.createdAt,
    required this.isRead,
    this.entityId,
    this.deepLink,
    this.delivered = false,
  });

  final int id;
  final String eventType;
  final String category;
  final String title;
  final String body;
  final DateTime createdAt;
  final bool isRead;
  final String? entityId;
  final String? deepLink;
  final bool delivered;
}

class IndianFestivalEvent {
  const IndianFestivalEvent({
    required this.key,
    required this.name,
    required this.date,
    required this.greeting,
    required this.dateStatus,
    this.category = 'Festival',
    this.note,
  });

  final String key;
  final String name;
  final DateTime date;
  final String greeting;
  final String dateStatus;
  final String category;
  final String? note;

  factory IndianFestivalEvent.fromJson(Map<String, dynamic> json) {
    return IndianFestivalEvent(
      key: json['key'] as String,
      name: json['name'] as String,
      date: DateTime.parse(json['date'] as String),
      greeting: json['greeting'] as String,
      dateStatus: json['date_status'] as String,
      category: json['category'] as String? ?? 'Festival',
      note: json['note'] as String?,
    );
  }
}

class IndianFestivalDay {
  const IndianFestivalDay({
    required this.eventDate,
    required this.nextRefreshAt,
    required this.events,
  });

  final DateTime eventDate;
  final DateTime nextRefreshAt;
  final List<IndianFestivalEvent> events;

  factory IndianFestivalDay.fromJson(Map<String, dynamic> json) {
    final events = (json['events'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(IndianFestivalEvent.fromJson)
        .toList();
    return IndianFestivalDay(
      eventDate: DateTime.parse(json['event_date'] as String),
      nextRefreshAt: DateTime.parse(json['next_refresh_at'] as String),
      events: events,
    );
  }
}
