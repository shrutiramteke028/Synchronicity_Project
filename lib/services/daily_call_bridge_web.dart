import 'dart:async';
import 'dart:js_util' as js_util;
import 'dart:ui_web' as ui_web;
import 'dart:html' as html;

import 'package:flutter/material.dart';

class DailyCallController extends ChangeNotifier {
  DailyCallController() : viewType = 'synchronicity-daily-${_nextId++}';

  static int _nextId = 0;

  final String viewType;

  String status = 'Preparing camera and microphone…';

  int participantCount = 0;

  bool joined = false;
  bool audioEnabled = true;
  bool videoEnabled = true;

  dynamic _call;

  bool _disposed = false;

  // Prevent notifications after controller disposal.
  void _notifyIfAlive() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  Future<void> join({
    required String roomUrl,
    required String meetingToken,
  }) async {
    if (_disposed || _call != null) return;

    final container = html.DivElement()
      ..style.width = '100%'
      ..style.height = '100%'
      ..style.minHeight = '420px';

    ui_web.platformViewRegistry.registerViewFactory(
      viewType,
      (int viewId) => container,
    );

    final daily = js_util.getProperty(
      html.window,
      'DailyIframe',
    );

    if (daily == null) {
      status = 'Daily Web SDK did not load. Check your network connection.';
      _notifyIfAlive();
      return;
    }

    final options = js_util.jsify({
      'iframeStyle': {
        'width': '100%',
        'height': '100%',
        'border': '0',
        'borderRadius': '18px',
      },
      'showLeaveButton': false,
    });

    _call = js_util.callMethod(
      daily,
      'createFrame',
      [container, options],
    );

    _listen('joined-meeting', (_) {
      if (_disposed) return;

      joined = true;
      status = 'Connected';

      _refreshParticipants();
    });

    _listen('left-meeting', (_) {
      if (_disposed) return;

      joined = false;
      status = 'Call ended';
      participantCount = 0;

      _notifyIfAlive();
    });

    _listen('participant-joined', (_) {
      _refreshParticipants();
    });

    _listen('participant-left', (_) {
      _refreshParticipants();
    });

    _listen('participant-updated', (_) {
      _refreshParticipants();
    });

    _listen('error', (event) {
      if (_disposed) return;

      status = _errorMessage(event);
      _notifyIfAlive();
    });

    try {
      status = 'Joining family call…';
      _notifyIfAlive();

      await js_util.promiseToFuture<dynamic>(
        js_util.callMethod(
          _call,
          'join',
          [
            js_util.jsify({
              'url': roomUrl,
              'token': meetingToken,
            })
          ],
        ),
      );
    } catch (_) {
      if (_disposed) return;

      status =
          'Unable to connect to the family call. Check camera and microphone permissions.';

      _notifyIfAlive();
    }
  }

  void _listen(
    String eventName,
    void Function(dynamic) callback,
  ) {
    if (_disposed || _call == null) return;

    js_util.callMethod(
      _call,
      'on',
      [
        eventName,
        js_util.allowInterop(callback),
      ],
    );
  }

  void _refreshParticipants() {
    if (_call == null || _disposed) return;

    try {
      final participants = js_util.callMethod(
        _call,
        'participants',
        [],
      );

      final values = js_util.callMethod(
        js_util.getProperty(js_util.globalThis, 'Object'),
        'values',
        [participants],
      );

      final dartValues = js_util.dartify(values);

      participantCount =
          dartValues is List<dynamic> ? dartValues.length : 0;

      _notifyIfAlive();
    } catch (_) {
      // Daily Prebuilt iframe remains authoritative.
    }
  }

  String _errorMessage(dynamic event) {
    try {
      final error = js_util.getProperty(event, 'error');

      final message =
          js_util.getProperty(error, 'msg') ??
          js_util.getProperty(error, 'type');

      if (message is String && message.isNotEmpty) {
        return message;
      }
    } catch (_) {}

    return 'Daily call connection error.';
  }

  Future<void> setAudioEnabled(bool enabled) async {
    if (_disposed) return;

    audioEnabled = enabled;

    try {
      if (_call != null) {
        await js_util.promiseToFuture<dynamic>(
          js_util.callMethod(
            _call,
            'setLocalAudio',
            [enabled],
          ),
        );
      }
    } catch (_) {
      if (_disposed) return;
      rethrow;
    }

    _notifyIfAlive();
  }

  Future<void> setVideoEnabled(bool enabled) async {
    if (_disposed) return;

    videoEnabled = enabled;

    try {
      if (_call != null) {
        await js_util.promiseToFuture<dynamic>(
          js_util.callMethod(
            _call,
            'setLocalVideo',
            [enabled],
          ),
        );
      }
    } catch (_) {
      if (_disposed) return;
      rethrow;
    }

    _notifyIfAlive();
  }

  Future<void> leave() async {
    final call = _call;

    if (call == null) return;

    // Detach the call immediately to prevent duplicate cleanup.
    _call = null;

    try {
      await js_util.promiseToFuture<dynamic>(
        js_util.callMethod(
          call,
          'leave',
          [],
        ),
      );
    } catch (_) {
      // Continue cleanup even if leaving fails.
    } finally {
      try {
        js_util.callMethod(call, 'destroy', []);
      } catch (_) {}

      joined = false;
      participantCount = 0;
      status = 'Call ended';

      _notifyIfAlive();
    }
  }

  @override
  void dispose() {
    if (_disposed) return;

    _disposed = true;

    // Cleanup asynchronously without notifying disposed listeners.
    unawaited(leave());

    super.dispose();
  }
}

class DailyCallView extends StatelessWidget {
  const DailyCallView({
    super.key,
    required this.controller,
  });

  final DailyCallController controller;

  @override
  Widget build(BuildContext context) {
    return HtmlElementView(
      viewType: controller.viewType,
    );
  }
}