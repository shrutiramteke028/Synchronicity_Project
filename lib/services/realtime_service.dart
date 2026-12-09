import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import 'auth_api_service.dart';

class RealtimeAvailabilityEvent {
  const RealtimeAvailabilityEvent({
    required this.userId,
    required this.name,
    required this.currentTimezone,
    required this.availability,
    required this.emergencyBusy,
    this.sleepStartMinutes,
    this.sleepEndMinutes,
  });

  final int userId;
  final String name;
  final String currentTimezone;
  final String availability;
  final bool emergencyBusy;
  final int? sleepStartMinutes;
  final int? sleepEndMinutes;

  factory RealtimeAvailabilityEvent.fromJson(Map<String, dynamic> json) {
    return RealtimeAvailabilityEvent(
      userId: json['user_id'] as int,
      name: json['name'] as String? ?? '',
      currentTimezone: json['current_timezone'] as String? ?? 'UTC',
      availability: json['availability'] as String? ?? 'AVAILABLE',
      emergencyBusy: json['emergency_busy'] as bool? ?? false,
      sleepStartMinutes: json['sleep_start_minutes'] as int?,
      sleepEndMinutes: json['sleep_end_minutes'] as int?,
    );
  }
}

class RealtimeLocationEvent {
  const RealtimeLocationEvent({
    required this.type,
    required this.userId,
    required this.name,
    this.latitude,
    this.longitude,
    this.lastUpdated,
  });

  final String type;
  final int userId;
  final String name;
  final double? latitude;
  final double? longitude;
  final DateTime? lastUpdated;

  factory RealtimeLocationEvent.fromJson(String type, Map<String, dynamic> json) {
    return RealtimeLocationEvent(
      type: type,
      userId: json['user_id'] as int,
      name: json['name'] as String? ?? '',
      latitude: (json['latitude'] as num?)?.toDouble(),
      longitude: (json['longitude'] as num?)?.toDouble(),
      lastUpdated: json['last_updated'] == null
          ? null
          : DateTime.tryParse(json['last_updated'] as String),
    );
  }
}


class RealtimeCallEvent {
  const RealtimeCallEvent({required this.type, required this.callId, required this.familyId, required this.initiatedBy, required this.callerName, this.timeoutSeconds = 30});
  final String type;
  final int callId;
  final int familyId;
  final int initiatedBy;
  final String callerName;
  final int timeoutSeconds;
  factory RealtimeCallEvent.fromJson(String type, Map<String, dynamic> json) => RealtimeCallEvent(
    type: type, callId: json['id'] as int, familyId: json['family_id'] as int,
    initiatedBy: json['initiated_by'] as int, callerName: json['caller_name'] as String? ?? 'A family member',
    timeoutSeconds: json['timeout_seconds'] as int? ?? 30);
}

class FamilyRealtimeService {
  FamilyRealtimeService({AuthTokenStore? tokenStore})
      : _tokenStore = tokenStore ?? SharedPreferencesTokenStore();

  static String get _httpBaseUrl {
    const configured = String.fromEnvironment('API_BASE_URL');
    if (configured.isNotEmpty) return configured;
    return kIsWeb ? 'http://127.0.0.1:8000' : 'http://10.0.2.2:8000';
  }

  final AuthTokenStore _tokenStore;
  final _events = StreamController<RealtimeAvailabilityEvent>.broadcast();
  final _locationEvents = StreamController<RealtimeLocationEvent>.broadcast();
  final _callEvents = StreamController<RealtimeCallEvent>.broadcast();
  final _status = StreamController<FamilyRealtimeStatus>.broadcast();
  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  Timer? _reconnectTimer;
  Timer? _heartbeatTimer;
  bool _closed = false;
  int _attempt = 0;
  final Set<String> _seenEventIds = <String>{};

  Stream<RealtimeAvailabilityEvent> get events => _events.stream;
  Stream<RealtimeLocationEvent> get locationEvents => _locationEvents.stream;
  Stream<RealtimeCallEvent> get callEvents => _callEvents.stream;
  Stream<FamilyRealtimeStatus> get status => _status.stream;

  Future<void> connect() async {
    _closed = false;
    _reconnectTimer?.cancel();
    await _open();
  }

  Future<void> _open() async {
    if (_closed || _channel != null) return;
    final token = await _tokenStore.read();
    if (_closed) return;
    if (token == null || token.isEmpty) {
      _publishStatus(FamilyRealtimeStatus.disconnected);
      return;
    }

    _publishStatus(_attempt == 0
        ? FamilyRealtimeStatus.connecting
        : FamilyRealtimeStatus.reconnecting);
    final httpUri = Uri.parse(_httpBaseUrl);
    final scheme = httpUri.scheme == 'https' ? 'wss' : 'ws';
    final wsUri = Uri(
      scheme: scheme,
      host: httpUri.host,
      port: httpUri.hasPort ? httpUri.port : null,
      path: '/ws/family',
      queryParameters: {'token': token},
    );

    try {
      final channel = WebSocketChannel.connect(wsUri);
      _channel = channel;
      await channel.ready;
      _attempt = 0;
      _publishStatus(FamilyRealtimeStatus.connected);
      _heartbeatTimer?.cancel();
      _heartbeatTimer = Timer.periodic(const Duration(seconds: 20), (_) {
        try {
          channel.sink.add(jsonEncode({'type': 'ping'}));
        } catch (_) {
          _handleDisconnect();
        }
      });
      _subscription = channel.stream.listen(
        _handleMessage,
        onError: (_) => _handleDisconnect(),
        onDone: _handleDisconnect,
        cancelOnError: true,
      );
    } catch (_) {
      _channel = null;
      _scheduleReconnect();
    }
  }

  void _handleMessage(dynamic message) {
    dynamic decoded;
    try {
      decoded = message is String ? jsonDecode(message) : message;
    } catch (_) {
      return;
    }
    if (decoded is! Map) return;
    final payload = Map<String, dynamic>.from(decoded);
    final eventId = payload['event_id'];
    if (eventId is String && eventId.isNotEmpty) {
      if (!_seenEventIds.add(eventId)) return;
      if (_seenEventIds.length > 500) _seenEventIds.remove(_seenEventIds.first);
    }
    final type = payload['type'];
    if (type is String && type.startsWith('call.')) {
      final call = payload['call'];
      if (call is Map && !_callEvents.isClosed) _callEvents.add(RealtimeCallEvent.fromJson(type, Map<String, dynamic>.from(call)));
      return;
    }
    if (type == 'location.updated' ||
        type == 'location.sharing_started' ||
        type == 'location.sharing_stopped') {
      final member = payload['member'];
      if (member is Map && !_locationEvents.isClosed) {
        _locationEvents.add(
          RealtimeLocationEvent.fromJson(
            type as String,
            Map<String, dynamic>.from(member),
          ),
        );
      }
      return;
    }
    if (type != 'availability.updated') return;
    final member = payload['member'];
    if (member is Map && !_events.isClosed) {
      _events.add(RealtimeAvailabilityEvent.fromJson(
        Map<String, dynamic>.from(member),
      ));
    }
  }

  void _handleDisconnect() {
    _heartbeatTimer?.cancel();
    _heartbeatTimer = null;
    _subscription = null;
    _channel = null;
    if (_closed) return;
    _publishStatus(FamilyRealtimeStatus.reconnecting);
    _scheduleReconnect();
  }

  void _scheduleReconnect() {
    if (_closed || _reconnectTimer?.isActive == true) return;
    final exponent = _attempt.clamp(0, 5) as int;
    final seconds = 1 << exponent;
    _attempt = (_attempt + 1).clamp(0, 6) as int;
    _reconnectTimer = Timer(Duration(seconds: seconds), () {
      _reconnectTimer = null;
      _open();
    });
  }

  void _publishStatus(FamilyRealtimeStatus value) {
    if (!_status.isClosed) _status.add(value);
  }

  Future<void> dispose() async {
    _closed = true;
    _reconnectTimer?.cancel();
    _heartbeatTimer?.cancel();
    await _subscription?.cancel();
    await _channel?.sink.close();
    await _events.close();
    await _locationEvents.close();
    await _callEvents.close();
    await _status.close();
  }
}

enum FamilyRealtimeStatus { connecting, connected, reconnecting, disconnected }
