import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../services/auth_api_service.dart';
import '../services/family_api_service.dart';
import '../services/phase_one_services.dart';
import '../theme/app_typography.dart';
import 'flow_screens.dart';
import 'family_call_screen.dart';
import 'live_location_screen.dart';
import 'children_dashboard_screen.dart';

class NotificationDestinationScreen extends StatefulWidget {
  const NotificationDestinationScreen({super.key, required this.link});

  final NotificationDeepLink link;

  @override
  State<NotificationDestinationScreen> createState() => _NotificationDestinationScreenState();
}

class _NotificationDestinationScreenState extends State<NotificationDestinationScreen> {
  final _familyService = FamilyApiService();
  String? _error;

  @override
  void initState() {
    super.initState();
    _resolve();
  }

  Future<void> _resolve() async {
    try {
      if (widget.link.destination == 'invitation') {
        final code = widget.link.invitationCode;
        if (code == null) throw const AuthApiException('This invitation link is invalid.');
        final family = await _familyService.validateInvitation(code);
        if (mounted) _replace(SignupLoginScreen(invitationFamily: family, invitationCode: code, initialSignup: true));
        return;
      }
      final membership = await _familyService.getMyFamily();
      if (membership.family == null || membership.family!.id != widget.link.familyId) {
        throw const AuthApiException('You are not authorized to open this family notification.');
      }
      final family = membership.family!;
      AppSession.instance.applyBackendMembership(family: family, admin: membership.role == UserRole.admin);
      if (widget.link.destination == 'members') {
        if (mounted) _replace(const ManageMembersScreen());
        return;
      }
      if (widget.link.destination == 'call' && widget.link.callId != null) {
        if (mounted) _replace(FamilyCallScreen(family: family, callId: widget.link.callId));
        return;
      }
      if (widget.link.destination == 'children') {
        if (mounted) _replace(ChildrenDashboardScreen(isAdmin: AppSession.instance.isAdmin));
        return;
      }
      if (widget.link.destination == 'location') {
        if (mounted) _replace(LiveLocationScreen(family: family));
        return;
      }
      final availability = await _familyService.getMyAvailability();
      AppSession.instance.timezone = availability.currentTimezone;
      AppSession.instance.availability = availability.availability;
      AppSession.instance.sleepStartMinutes = availability.sleepStartMinutes;
      AppSession.instance.sleepEndMinutes = availability.sleepEndMinutes;
      if (mounted) {
        _replace(
          availability.timezoneSetupCompleted
              ? FamilyDashboardScreen(family: family, isAdmin: AppSession.instance.isAdmin)
              : TimezoneSetupScreen(family: family),
        );
      }
    } on AuthApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Unable to open this notification destination.');
    }
  }

  void _replace(Widget page) {
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute<void>(builder: (_) => page),
      (_) => false,
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Notification')),
      body: Center(
        child: _error == null
            ? const CircularProgressIndicator()
            : Padding(
                padding: const EdgeInsets.all(24),
                child: Text(_error!, textAlign: TextAlign.center, style: AppTypography.body),
              ),
      ),
    );
  }
}
