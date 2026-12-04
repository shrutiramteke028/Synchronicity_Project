import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../services/family_api_service.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class NotificationPreferencesScreen extends StatefulWidget {
  const NotificationPreferencesScreen({super.key});

  @override
  State<NotificationPreferencesScreen> createState() => _NotificationPreferencesState();
}

class _NotificationPreferencesState extends State<NotificationPreferencesScreen> {
  final _api = FamilyApiService();
  NotificationPreferences? _preferences;
  String? _error;
  bool _loading = true;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final value = await _api.getNotificationPreferences();
      if (mounted) setState(() { _preferences = value; _loading = false; });
    } catch (error) {
      if (mounted) setState(() { _error = error.toString(); _loading = false; });
    }
  }

  Future<void> _set(String key, bool value) async {
    final current = _preferences;
    if (current == null) return;
    setState(() => _saving = true);
    try {
      final updated = await _api.updateNotificationPreferences({key: value});
      if (mounted) setState(() { _preferences = updated; _saving = false; });
    } catch (error) {
      if (mounted) setState(() { _error = error.toString(); _saving = false; });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const AppPage(title: 'Notifications', child: Center(child: CircularProgressIndicator()));
    final preferences = _preferences;
    if (preferences == null) return AppPage(title: 'Notifications', child: Text(_error ?? 'Unable to load notification settings.', style: AppTypography.body));
    final rows = <String, bool>{
      'Availability updates': preferences.availabilityUpdates,
      'Emergency Busy alerts': preferences.emergencyBusyAlerts,
      'Family invitations': preferences.familyInvitations,
      'Family membership updates': preferences.familyMembershipUpdates,
      'AI prediction suggestions': preferences.aiPredictionSuggestions,
    };
    final keys = <String>['availability_updates', 'emergency_busy_alerts', 'family_invitations', 'family_membership_updates', 'ai_prediction_suggestions'];
    return AppPage(
      title: 'Notifications',
      subtitle: 'Choose which family updates reach this account.',
      child: AppCard(
        child: Column(
          children: [
            for (var index = 0; index < rows.length; index++)
              SwitchListTile.adaptive(
                contentPadding: EdgeInsets.zero,
                activeColor: AppColors.deepLavender,
                title: Text(rows.keys.elementAt(index), style: AppTypography.label),
                value: rows.values.elementAt(index),
                onChanged: _saving ? null : (value) => _set(keys[index], value),
              ),
            if (_error != null) Text(_error!, style: const TextStyle(color: AppColors.pink)),
          ],
        ),
      ),
    );
  }
}
