import 'dart:async';

import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../services/auth_api_service.dart';
import '../services/family_api_service.dart';
import '../services/livekit_call_controller.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class FamilyCallScreen extends StatefulWidget {
  const FamilyCallScreen({
    super.key,
    required this.family,
    this.callId,
    this.startCall = false,
  });

  final Family family;
  final int? callId;
  final bool startCall;

  @override
  State<FamilyCallScreen> createState() => _FamilyCallScreenState();
}

class _FamilyCallScreenState extends State<FamilyCallScreen> {
  final _api = FamilyApiService();
  final _livekit = LiveKitCallController();
  FamilyCall? _call;
  late Future<void> _connectTask;
  Future<void>? _backendLeaveFuture;
  String? _error;
  bool _loading = true;
  bool _leaving = false;
  bool _allowPop = false;
  bool _wasConnected = false;
  bool _backendLeaveSucceeded = false;
  int? _leftCallId;

  @override
  void initState() {
    super.initState();
    _livekit.addListener(_onLiveKitChanged);
    _connectTask = _connect();
  }

  Future<void> _connect() async {
    try {
      final session = widget.startCall
          ? await _api.startFamilyCall()
          : await _api.joinFamilyCall(widget.callId!);
      _call = session.call;
      _backendLeaveSucceeded = false;
      _leftCallId = null;
      if (!mounted) {
        await _leaveBackend(session.call.id);
        return;
      }
      setState(() => _loading = false);
      if (_leaving) return;

      try {
        await _livekit.join(
          serverUrl: session.livekitUrl,
          accessToken: session.livekitToken,
        );
      } catch (error) {
        try {
          await _leaveBackend(session.call.id);
        } catch (leaveError) {
          _error = 'Unable to connect to the family call. Please try again.';
        }
        _error ??= 'Unable to connect to the family call. Please try again.';
      }
    } on AuthApiException catch (error) {
      _error = error.message;
    } catch (error) {
      _error = 'Unable to connect to the family call. Please try again.';
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _onLiveKitChanged() {
    if (_livekit.joined) {
      _wasConnected = true;
      return;
    }
    if (_wasConnected && !_leaving && _call != null) {
      _wasConnected = false;
      unawaited(_recordUnexpectedDeparture());
    }
  }

  Future<void> _recordUnexpectedDeparture() async {
    final call = _call;
    if (call == null) return;
    try {
      await _leaveBackend(call.id);
    } catch (error) {
      if (mounted) {
        setState(() => _error = 'Your call ended unexpectedly. Please try again.');
      }
    }
  }

  Future<void> _leaveBackend(int callId) {
    if (_backendLeaveSucceeded && _leftCallId == callId) return Future<void>.value();
    final inFlight = _backendLeaveFuture;
    if (inFlight != null) return inFlight;

    final request = _api.leaveFamilyCall(callId).then<void>((_) {
      _backendLeaveSucceeded = true;
      _leftCallId = callId;
    });
    final tracked = request.whenComplete(() => _backendLeaveFuture = null);
    _backendLeaveFuture = tracked;
    return tracked;
  }

  Future<void> _leave() async {
    if (_leaving) return;
    _leaving = true;
    if (mounted) setState(() => _error = null);
    try {
      await _connectTask;
      try {
        await _livekit.leave();
      } catch (error) {
        _error = 'Unable to end the call cleanly. Please try again.';
      }
      final call = _call;
      if (call != null) await _leaveBackend(call.id);
      if (!mounted) return;
      setState(() => _allowPop = true);
      await WidgetsBinding.instance.endOfFrame;
      if (mounted && ModalRoute.of(context)?.isCurrent == true) Navigator.of(context).pop();
    } catch (error) {
      if (mounted) {
        setState(() {
          _leaving = false;
          _allowPop = false;
          _error = 'Your call has ended, but we could not update its status. Please try again.';
        });
      }
    }
  }

  Future<void> _toggleAudio() async {
    try {
      await _livekit.setAudioEnabled(!_livekit.audioEnabled);
    } catch (error) {
      if (mounted) setState(() => _error = 'Unable to change the microphone setting. Please try again.');
    }
  }

  Future<void> _toggleVideo() async {
    try {
      await _livekit.setVideoEnabled(!_livekit.videoEnabled);
    } catch (error) {
      if (mounted) setState(() => _error = 'Unable to change the camera setting. Please try again.');
    }
  }

  Future<void> _switchCamera() async {
    try {
      await _livekit.switchCamera();
    } catch (error) {
      if (mounted) setState(() => _error = 'Unable to switch cameras. Please try again.');
    }
  }

  Future<void> _toggleSpeaker() async {
    try {
      await _livekit.setSpeakerEnabled(!_livekit.speakerEnabled);
    } catch (error) {
      if (mounted) setState(() => _error = 'Unable to change the speaker setting. Please try again.');
    }
  }

  Future<void> _onBackRequested(bool didPop) async {
    if (!didPop && !_leaving) await _leave();
  }

  @override
  void dispose() {
    _livekit.removeListener(_onLiveKitChanged);
    final callId = _call?.id;
    if (callId != null && !_backendLeaveSucceeded) {
      unawaited(_leaveBackend(callId).catchError((Object _) {}));
    }
    _livekit.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return PopScope<Object?>(
      canPop: _allowPop,
      onPopInvoked: (didPop) => unawaited(_onBackRequested(didPop)),
      child: AppPage(
        title: 'Family Call',
        subtitle: '${widget.family.name} · Secure family call',
        showBack: false,
        child: _loading
            ? const Column(
                children: [
                  CircularProgressIndicator(),
                  SizedBox(height: 12),
                  Text('Starting secure family call…'),
                ],
              )
            : _call == null
                ? _buildStartError()
                : AnimatedBuilder(
                    animation: _livekit,
                    builder: (context, _) => _buildCallContent(),
                  ),
      ),
    );
  }

  Widget _buildStartError() {
    return Column(
      children: [
        const SoftIllustration(icon: Icons.videocam_off_outlined),
        const SizedBox(height: 16),
        Text(_error ?? 'The family call could not be started.', textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
        const SizedBox(height: 16),
        SecondaryButton(label: _leaving ? 'Leaving…' : 'Back', onPressed: _leaving ? null : _leave),
      ],
    );
  }

  Widget _buildCallContent() {
    final errorText = _error ?? _livekit.error;
    final Widget videoContent = _livekit.joined
        ? LiveKitVideoGrid(controller: _livekit)
        : Container(
            alignment: Alignment.center,
            color: AppColors.softPink,
            child: Text(
              errorText ?? 'Connecting to your family call…',
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.pink),
            ),
          );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AppCard(
          child: Row(
            children: [
              Icon(_livekit.mediaConnected ? Icons.wifi : Icons.wifi_find, color: _livekit.mediaConnected ? AppColors.success : AppColors.deepLavender),
              const SizedBox(width: 8),
              Expanded(child: Text(_livekit.status, style: AppTypography.label)),
              Text('${_livekit.participantCount} participants', style: AppTypography.label),
            ],
          ),
        ),
        if (errorText != null) ...[
          const SizedBox(height: 10),
          AppCard(color: AppColors.softPink, child: Text(errorText, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink))),
        ],
        const SizedBox(height: 12),
        SizedBox(
          height: 460,
          child: ClipRRect(
            borderRadius: BorderRadius.circular(18),
            child: videoContent,
          ),
        ),
        const SizedBox(height: 12),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          alignment: WrapAlignment.center,
          children: [
            OutlinedButton.icon(onPressed: _livekit.joined && !_leaving ? _toggleAudio : null, icon: Icon(_livekit.audioEnabled ? Icons.mic : Icons.mic_off), label: Text(_livekit.audioEnabled ? 'Mute' : 'Unmute')),
            OutlinedButton.icon(onPressed: _livekit.joined && !_leaving ? _toggleVideo : null, icon: Icon(_livekit.videoEnabled ? Icons.videocam : Icons.videocam_off), label: Text(_livekit.videoEnabled ? 'Camera off' : 'Camera on')),
            OutlinedButton.icon(onPressed: _livekit.joined && !_leaving ? _switchCamera : null, icon: const Icon(Icons.flip_camera_android), label: const Text('Switch camera')),
            OutlinedButton.icon(onPressed: _livekit.joined && !_leaving ? _toggleSpeaker : null, icon: Icon(_livekit.speakerEnabled ? Icons.volume_up : Icons.volume_off), label: Text(_livekit.speakerEnabled ? 'Speaker' : 'Earpiece')),
          ],
        ),
        const SizedBox(height: 10),
        PrimaryButton(label: _leaving ? 'Leaving…' : 'Leave call', icon: Icons.call_end, onPressed: _leaving ? null : _leave),
      ],
    );
  }
}
