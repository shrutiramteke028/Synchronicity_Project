import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../services/family_api_service.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class NotificationPreferencesScreen extends StatefulWidget {
  const NotificationPreferencesScreen({super.key, this.embedded = false});

  final bool embedded;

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
      if (mounted) setState(() { _error = 'Unable to load or save notification settings. Please try again.'; _loading = false; });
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
      if (mounted) setState(() { _error = 'Unable to load or save notification settings. Please try again.'; _saving = false; });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      final loading = const Center(child: CircularProgressIndicator());
      return widget.embedded ? loading : AppPage(title: 'Notifications', child: loading);
    }
    final preferences = _preferences;
    if (preferences == null) {
      final error = Text(_error ?? 'Unable to load notification settings.', style: AppTypography.body);
      return widget.embedded ? Padding(padding: const EdgeInsets.all(20), child: error) : AppPage(title: 'Notifications', child: error);
    }
    final rows = <String, bool>{
      'Availability updates': preferences.availabilityUpdates,
      'Emergency Busy alerts': preferences.emergencyBusyAlerts,
      'Family invitations': preferences.familyInvitations,
      'Family updates and special-day reminders': preferences.familyMembershipUpdates,
      'AI prediction suggestions': preferences.aiPredictionSuggestions,
      'Location sharing updates': preferences.locationSharingUpdates,
    };
    final keys = <String>['availability_updates', 'emergency_busy_alerts', 'family_invitations', 'family_membership_updates', 'ai_prediction_suggestions', 'location_sharing_updates'];
    final content = AppCard(
      padding: const EdgeInsets.fromLTRB(14, 8, 14, 10),
      child: Column(
        children: [
          for (var index = 0; index < rows.length; index++)
            SwitchListTile.adaptive(
              contentPadding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
              secondary: Icon(
                [Icons.schedule_rounded, Icons.warning_amber_rounded, Icons.mail_outline_rounded, Icons.favorite_outline_rounded, Icons.auto_awesome_rounded, Icons.location_on_outlined][index],
                color: AppColors.primaryLavender,
                size: 20,
              ),
              activeColor: AppColors.deepLavender,
              title: Text(rows.keys.elementAt(index), style: AppTypography.label),
              value: rows.values.elementAt(index),
              onChanged: _saving ? null : (value) => _set(keys[index], value),
            ),
          if (_error != null) Padding(padding: const EdgeInsets.all(8), child: Text(_error!, style: const TextStyle(color: AppColors.pink))),
        ],
      ),
    );
    if (widget.embedded) {
      return SingleChildScrollView(padding: const EdgeInsets.fromLTRB(20, 8, 20, 24), child: content);
    }
    return AppPage(
      title: 'Notifications',
      subtitle: 'Choose which family updates reach this account.',
      child: content,
    );
  }
}
