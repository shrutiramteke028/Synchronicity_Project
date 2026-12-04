import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../services/auth_api_service.dart';
import '../services/daily_call_bridge.dart';
import '../services/family_api_service.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class FamilyCallScreen extends StatefulWidget {
  const FamilyCallScreen({super.key, required this.family, this.callId, this.startCall = false});

  final Family family;
  final int? callId;
  final bool startCall;

  @override
  State<FamilyCallScreen> createState() => _FamilyCallScreenState();
}

class _FamilyCallScreenState extends State<FamilyCallScreen> {
  final _api = FamilyApiService();
  final _daily = DailyCallController();
  FamilyCall? _call;
  String? _error;
  bool _loading = true;
  bool _leaving = false;

  @override
  void initState() {
    super.initState();
    _connect();
  }

  Future<void> _connect() async {
    try {
      final session = widget.startCall
          ? await _api.startFamilyCall()
          : await _api.joinFamilyCall(widget.callId!);
      if (!mounted) return;
      setState(() {
        _call = session.call;
        _loading = false;
      });
      await _daily.join(roomUrl: session.roomUrl, meetingToken: session.meetingToken);
      if (mounted) setState(() {});
    } on AuthApiException catch (error) {
      if (mounted) setState(() { _loading = false; _error = error.message; });
    } catch (_) {
      if (mounted) setState(() { _loading = false; _error = 'Unable to connect to the family call.'; });
    }
  }

  Future<void> _leave() async {
    if (_leaving) return;
    setState(() => _leaving = true);
    try {
      await _daily.leave();
      if (_call != null) await _api.leaveFamilyCall(_call!.id);
      if (mounted) Navigator.of(context).pop();
    } on AuthApiException catch (error) {
      if (mounted) setState(() { _leaving = false; _error = error.message; });
    }
  }

  @override
  void dispose() {
    _daily.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Family Call',
      subtitle: '${widget.family.name} · Secure Daily.co call',
      showBack: false,
      child: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Column(
                  children: [
                    const SoftIllustration(icon: Icons.videocam_off_outlined),
                    const SizedBox(height: 16),
                    Text(_error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
                    const SizedBox(height: 16),
                    SecondaryButton(label: 'Back', onPressed: () => Navigator.pop(context)),
                  ],
                )
              : AnimatedBuilder(
                  animation: _daily,
                  builder: (context, _) => Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      AppCard(
                        child: Row(
                          children: [
                            Icon(_daily.joined ? Icons.wifi : Icons.wifi_find, color: AppColors.deepLavender),
                            const SizedBox(width: 8),
                            Expanded(child: Text(_daily.status, style: AppTypography.label)),
                            Text('${_daily.participantCount} connected', style: AppTypography.label),
                          ],
                        ),
                      ),
                      const SizedBox(height: 12),
                      SizedBox(height: 460, child: ClipRRect(borderRadius: BorderRadius.circular(18), child: DailyCallView(controller: _daily))),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          Expanded(child: OutlinedButton.icon(onPressed: () => _daily.setAudioEnabled(!_daily.audioEnabled), icon: Icon(_daily.audioEnabled ? Icons.mic : Icons.mic_off), label: Text(_daily.audioEnabled ? 'Mute' : 'Unmute'))),
                          const SizedBox(width: 8),
                          Expanded(child: OutlinedButton.icon(onPressed: () => _daily.setVideoEnabled(!_daily.videoEnabled), icon: Icon(_daily.videoEnabled ? Icons.videocam : Icons.videocam_off), label: Text(_daily.videoEnabled ? 'Camera off' : 'Camera on'))),
                        ],
                      ),
                      const SizedBox(height: 10),
                      PrimaryButton(label: _leaving ? 'Leaving…' : 'Leave call', icon: Icons.call_end, onPressed: _leaving ? null : _leave),
                      if (_error != null) ...[
                        const SizedBox(height: 10),
                        Text(_error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
                      ],
                    ],
                  ),
                ),
    );
  }
}
