import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:livekit_client/livekit_client.dart';

class LiveKitCallController extends ChangeNotifier {
  Room? _room;
  EventsListener<RoomEvent>? _events;
  bool _disposed = false;
  bool _reconnecting = false;

  String status = 'Preparing your family call…';
  String? error;
  bool joined = false;
  bool audioEnabled = true;
  bool videoEnabled = true;
  bool speakerEnabled = true;

  Room? get room => _room;
  bool get mediaConnected => joined && !_reconnecting;
  bool get reconnecting => _reconnecting;

  int get participantCount {
    final room = _room;
    if (room == null || !joined) return 0;
    return 1 + room.remoteParticipants.length;
  }

  Iterable<Participant> get participants sync* {
    final room = _room;
    if (room == null || !joined) return;
    final local = room.localParticipant;
    if (local != null) yield local;
    yield* room.remoteParticipants.values;
  }

  Future<void> join({required String serverUrl, required String accessToken}) async {
    if (_disposed) throw StateError('The LiveKit controller has been disposed.');
    if (serverUrl.isEmpty || accessToken.isEmpty) {
      throw ArgumentError('Call connection details are missing. Please try again.');
    }
    if (joined) return;

    status = 'Connecting to your family call…';
    error = null;
    _notifyIfAlive();
    final room = Room();
    _room = room;
    _events = room.createListener()
      ..on<RoomReconnectingEvent>((_) {
        _reconnecting = true;
        status = 'Reconnecting…';
        _notifyIfAlive();
      })
      ..on<RoomReconnectedEvent>((_) {
        _reconnecting = false;
        status = 'Connected';
        _notifyIfAlive();
      })
      ..on<RoomDisconnectedEvent>((_) {
        joined = false;
        _reconnecting = false;
        status = error == null ? 'Disconnected' : 'Call error';
        _notifyIfAlive();
      })
      ..on<ParticipantConnectedEvent>((_) => _notifyIfAlive())
      ..on<ParticipantDisconnectedEvent>((_) => _notifyIfAlive())
      ..on<TrackSubscribedEvent>((_) => _notifyIfAlive())
      ..on<TrackUnsubscribedEvent>((_) => _notifyIfAlive())
      ..on<TrackMutedEvent>((_) => _notifyIfAlive())
      ..on<TrackUnmutedEvent>((_) => _notifyIfAlive());

    try {
      await room.connect(
        serverUrl,
        accessToken,
        roomOptions: const RoomOptions(adaptiveStream: true, dynacast: true),
      );
      if (_disposed) return;
      joined = true;
      _reconnecting = false;
      status = 'Connected';
      _notifyIfAlive();
      try {
        await room.localParticipant?.setCameraEnabled(true);
        videoEnabled = true;
      } catch (captureError) {
        videoEnabled = false;
        error = 'Camera unavailable. Check its permission and try again.';
      }
      try {
        await room.localParticipant?.setMicrophoneEnabled(true);
        audioEnabled = true;
      } catch (captureError) {
        audioEnabled = false;
        error ??= 'Microphone unavailable. Check its permission and try again.';
      }
      _notifyIfAlive();
    } catch (exception) {
      joined = false;
      status = 'Unable to connect';
      error = 'Unable to connect to the family call. Please try again.';
      _notifyIfAlive();
      await _disposeRoom();
      rethrow;
    }
  }

  Future<void> setAudioEnabled(bool enabled) async {
    final participant = _room?.localParticipant;
    if (!joined || participant == null) throw StateError('Join the call before changing the microphone.');
    await participant.setMicrophoneEnabled(enabled);
    audioEnabled = enabled;
    error = null;
    _notifyIfAlive();
  }

  Future<void> setVideoEnabled(bool enabled) async {
    final participant = _room?.localParticipant;
    if (!joined || participant == null) throw StateError('Join the call before changing the camera.');
    await participant.setCameraEnabled(enabled);
    videoEnabled = enabled;
    error = null;
    _notifyIfAlive();
  }

  Future<void> switchCamera() async {
    final participant = _room?.localParticipant;
    if (!joined || participant == null) throw StateError('Join the call before switching cameras.');
    final publication = participant.getTrackPublicationBySource(TrackSource.camera);
    final track = publication?.track;
    if (track is! LocalVideoTrack) {
      throw StateError('The camera is not currently available.');
    }
    final inputs = await Hardware.instance.videoInputs();
    if (inputs.length < 2) throw StateError('Camera switching is not available on this device.');
    final currentId = Hardware.instance.selectedVideoInput?.deviceId;
    final next = inputs.firstWhere(
      (device) => device.deviceId != currentId,
      orElse: () => inputs.first,
    );
    await track.switchCamera(next.deviceId);
    _notifyIfAlive();
  }

  Future<void> setSpeakerEnabled(bool enabled) async {
    await Hardware.instance.setSpeakerphoneOn(enabled);
    speakerEnabled = enabled;
    _notifyIfAlive();
  }

  Future<void> leave() async {
    await _disposeRoom();
    joined = false;
    _reconnecting = false;
    status = 'Disconnected';
    _notifyIfAlive();
  }

  Future<void> _disposeRoom() async {
    final events = _events;
    _events = null;
    events?.dispose();
    final room = _room;
    _room = null;
    if (room != null) {
      await room.disconnect();
      await room.dispose();
    }
  }

  void _notifyIfAlive() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    unawaited(_disposeRoom());
    super.dispose();
  }
}

class LiveKitVideoGrid extends StatelessWidget {
  const LiveKitVideoGrid({super.key, required this.controller});

  final LiveKitCallController controller;

  @override
  Widget build(BuildContext context) {
    final participants = controller.participants.toList(growable: false);
    if (participants.isEmpty) {
      return const Center(child: Text('Waiting for video…'));
    }
    return GridView.builder(
      padding: const EdgeInsets.all(8),
      gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: participants.length == 1 ? 1 : 2,
        crossAxisSpacing: 8,
        mainAxisSpacing: 8,
        childAspectRatio: 16 / 10,
      ),
      itemCount: participants.length,
      itemBuilder: (context, index) => _ParticipantVideoTile(participant: participants[index]),
    );
  }
}

class _ParticipantVideoTile extends StatelessWidget {
  const _ParticipantVideoTile({required this.participant});

  final Participant participant;

  VideoTrack? get _videoTrack {
    for (final publication in participant.videoTrackPublications) {
      final track = publication.track;
      if (!publication.muted && track is VideoTrack) return track;
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final track = _videoTrack;
    return ClipRRect(
      borderRadius: BorderRadius.circular(16),
      child: track == null
          ? Container(
              color: const Color(0xFFEFE7F7),
              alignment: Alignment.center,
              child: Text(participant.name ?? participant.identity),
            )
          : Stack(
              fit: StackFit.expand,
              children: [
                VideoTrackRenderer(track),
                Align(
                  alignment: Alignment.bottomLeft,
                  child: Container(
                    color: const Color(0x99000000),
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                    child: Text(
                      participant.name ?? participant.identity,
                      style: const TextStyle(color: Color(0xFFFFFFFF)),
                    ),
                  ),
                ),
              ],
            ),
    );
  }
}
