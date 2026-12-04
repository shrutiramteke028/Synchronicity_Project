import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/app_models.dart';
import '../services/auth_api_service.dart';
import '../services/family_api_service.dart';
import '../services/notification_service.dart';
import '../services/phase_one_services.dart';
import '../services/realtime_service.dart';
import 'availability_predictions_card.dart';
import 'harmony_recommendations_card.dart';
import 'notification_preferences_screen.dart';
import 'notification_center_screen.dart';
import 'scheduling_proposals_screen.dart';
import 'family_call_screen.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

void _go(BuildContext context, Widget page) {
  Navigator.push(
    context,
    MaterialPageRoute<void>(builder: (_) => page),
  );
}

String? _required(String value, String label) {
  return value.trim().isEmpty ? '$label is required.' : null;
}

String? _emailError(String value) {
  if (value.trim().isEmpty) return 'Email is required.';
  final valid = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(value.trim());
  return valid ? null : 'Please enter a valid email address.';
}

String _formatSleepSummary() {
  final start = AppSession.instance.sleepStartMinutes;
  final end = AppSession.instance.sleepEndMinutes;
  if (start == null || end == null) return 'Default · 10:00 PM – 7:00 AM';
  String format(int minutes) {
    final hour = (minutes ~/ 60) % 24;
    final minute = minutes % 60;
    final suffix = hour >= 12 ? 'PM' : 'AM';
    final displayHour = hour % 12 == 0 ? 12 : hour % 12;
    return '$displayHour:${minute.toString().padLeft(2, '0')} $suffix';
  }
  return '${format(start)} – ${format(end)}';
}

class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(24, 18, 24, 28),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const BrandMark(),
              const Spacer(),
              const Text(
                'Find time for the\npeople who matter.',
                style: AppTypography.heading,
              ),
              const SizedBox(height: 16),
              const Text(
                'Bring your family together, even when life happens in different places.',
                style: AppTypography.body,
              ),
              const SizedBox(height: 36),
              const SoftIllustration(icon: Icons.people_alt_outlined),
              const Spacer(),
              PrimaryButton(
                label: 'Get Started',
                onPressed: () => _go(context, const SignupLoginScreen()),
              ),
              const SizedBox(height: 10),
              SecondaryButton(
                label: 'Join with an invitation',
                onPressed: () => _go(context, const InvitationCodeScreen()),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class SessionBootstrapScreen extends StatefulWidget {
  const SessionBootstrapScreen({super.key});

  @override
  State<SessionBootstrapScreen> createState() => _SessionBootstrapScreenState();
}

class _SessionBootstrapScreenState extends State<SessionBootstrapScreen> {
  final authService = AuthApiService();
  final familyService = FamilyApiService();
  String? error;

  @override
  void initState() {
    super.initState();
    _restore();
  }

  Future<void> _restore() async {
    try {
      final user = await authService.restoreSession();
      if (!mounted) return;
      if (user == null) {
        _replace(const WelcomeScreen());
        return;
      }
      AppSession.instance.userName = user.name;
      AppSession.instance.userEmail = user.email;
      final membership = await familyService.getMyFamily();
      if (!mounted) return;
      if (membership.family != null) {
        var family = membership.family!;
        if (membership.role == UserRole.admin) {
          final invitation = await familyService.getMyInvitation();
          if (!mounted) return;
          family = Family(
            id: family.id,
            name: family.name,
            invitationLink: invitation.link,
            creatorId: family.creatorId,
          );
        }
        AppSession.instance.applyBackendMembership(
          family: family,
          admin: membership.role == UserRole.admin,
        );
        final availability = await familyService.getMyAvailability();
        if (!mounted) return;
        AppSession.instance.timezone = availability.currentTimezone;
        AppSession.instance.availability = availability.availability;
        AppSession.instance.sleepStartMinutes = availability.sleepStartMinutes;
        AppSession.instance.sleepEndMinutes = availability.sleepEndMinutes;
        if (!availability.timezoneSetupCompleted) {
          _replace(TimezoneSetupScreen(family: family));
        } else {
          _replace(FamilyDashboardScreen(family: family, isAdmin: AppSession.instance.isAdmin));
        }
        return;
      }

      final pending = await familyService.getMyJoinRequest();
      if (!mounted) return;
      if (pending.request?.status == JoinRequestStatus.pending) {
        _replace(PendingApprovalScreen(family: pending.request!.family));
      } else {
        _replace(const NoFamilyScreen());
      }
    } on AuthApiException catch (exception) {
      if (!mounted) return;
      if (exception.statusCode == 401) {
        await authService.signOut();
        _replace(const WelcomeScreen());
      } else {
        setState(() => error = exception.message);
      }
    } catch (_) {
      if (mounted) setState(() => error = 'Unable to restore your session. Please try again.');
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
      body: Center(
        child: error == null
            ? const CircularProgressIndicator()
            : Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(error!, textAlign: TextAlign.center),
                    const SizedBox(height: 16),
                    PrimaryButton(label: 'Try again', onPressed: _restore),
                    TextButton(onPressed: () => _replace(const WelcomeScreen()), child: const Text('Back to login')),
                  ],
                ),
              ),
      ),
    );
  }
}

class SignupLoginScreen extends StatefulWidget {
  const SignupLoginScreen({
    super.key,
    this.invitationFamily,
    this.invitationCode,
    this.initialSignup = false,
  });

  final Family? invitationFamily;
  final String? invitationCode;
  final bool initialSignup;

  @override
  State<SignupLoginScreen> createState() => _SignupLoginState();
}

class _SignupLoginState extends State<SignupLoginScreen> {
  late bool signup = widget.initialSignup;
  final authService = AuthApiService();
  final familyService = FamilyApiService();
  final fullNameController = TextEditingController();
  final emailController = TextEditingController();
  final passwordController = TextEditingController();
  final confirmPasswordController = TextEditingController();
  Map<String, String?> errors = {};
  String? apiError;
  bool isSubmitting = false;

  @override
  void dispose() {
    fullNameController.dispose();
    emailController.dispose();
    passwordController.dispose();
    confirmPasswordController.dispose();
    super.dispose();
  }

  Future<void> submit() async {
    final nextErrors = <String, String?>{
      if (signup) 'fullName': _required(fullNameController.text, 'Full Name'),
      'email': _emailError(emailController.text),
      'password': _required(passwordController.text, 'Password'),
    };
    if (passwordController.text.isNotEmpty && passwordController.text.length < 8) {
      nextErrors['password'] = 'Password must be at least 8 characters.';
    }
    if (signup) {
      nextErrors['confirmPassword'] = _required(
        confirmPasswordController.text,
        'Confirm Password',
      );
      if (confirmPasswordController.text.isNotEmpty &&
          confirmPasswordController.text != passwordController.text) {
        nextErrors['confirmPassword'] = 'Passwords do not match.';
      }
    }
    setState(() {
      errors = nextErrors;
      apiError = null;
    });
    if (nextErrors.values.any((error) => error != null)) return;

    setState(() => isSubmitting = true);
    try {
      final result = signup
          ? await authService.register(
              name: fullNameController.text.trim(),
              email: emailController.text.trim(),
              password: passwordController.text,
            )
          : await authService.login(
              email: emailController.text.trim(),
              password: passwordController.text,
            );
      if (!mounted) return;
      AppSession.instance.userName = result.user.name;
      AppSession.instance.userEmail = result.user.email;
      await NotificationService().registerCurrentDevice();
      final invitationFamily = widget.invitationFamily;
      final membership = await familyService.getMyFamily();
      if (!mounted) return;
      if (membership.family != null) {
        var family = membership.family!;
        if (membership.role == UserRole.admin) {
          final invitation = await familyService.getMyInvitation();
          if (!mounted) return;
          family = Family(
            id: family.id,
            name: family.name,
            invitationLink: invitation.link,
            creatorId: family.creatorId,
          );
        }
        AppSession.instance.applyBackendMembership(
          family: family,
          admin: membership.role == UserRole.admin,
        );
        final availability = await familyService.getMyAvailability();
        if (!mounted) return;
        AppSession.instance.timezone = availability.currentTimezone;
        AppSession.instance.availability = availability.availability;
        AppSession.instance.sleepStartMinutes = availability.sleepStartMinutes;
        AppSession.instance.sleepEndMinutes = availability.sleepEndMinutes;
        if (!availability.timezoneSetupCompleted) {
          _go(context, TimezoneSetupScreen(family: family));
        } else {
          _go(
            context,
            FamilyDashboardScreen(
              family: family,
              isAdmin: AppSession.instance.isAdmin,
            ),
          );
        }
      } else {
        final pending = await familyService.getMyJoinRequest();
        if (!mounted) return;
        final pendingRequest = pending.request;
        if (pendingRequest?.status == JoinRequestStatus.pending) {
          _go(context, PendingApprovalScreen(family: pendingRequest!.family));
        } else if (invitationFamily != null && widget.invitationCode != null) {
          _go(
            context,
            JoinFamilyScreen(
              family: invitationFamily,
              invitationCode: widget.invitationCode!,
            ),
          );
        } else {
          _go(context, const NoFamilyScreen());
        }
      }
    } on AuthApiException catch (error) {
      if (mounted) setState(() => apiError = error.message);
    } finally {
      if (mounted) setState(() => isSubmitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: signup ? 'Create your account' : 'Welcome back',
      subtitle: signup
          ? "Let's make it easier to find time for the people you love."
          : "Let's find some time together.",
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (signup)
            AppField(
              label: 'Full Name',
              controller: fullNameController,
              errorText: errors['fullName'],
            ),
          AppField(
            label: 'Email',
            controller: emailController,
            errorText: errors['email'],
          ),
          AppField(
            label: 'Password',
            obscure: true,
            controller: passwordController,
            errorText: errors['password'],
          ),
          if (signup)
            AppField(
              label: 'Confirm Password',
              obscure: true,
              controller: confirmPasswordController,
              errorText: errors['confirmPassword'],
            ),
          if (apiError != null) ...[
            const SizedBox(height: 8),
            Text(
              apiError!,
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.pink),
            ),
          ],
          PrimaryButton(
            label: isSubmitting
                ? 'Connecting…'
                : signup
                    ? 'Create Account'
                    : 'Log In',
            onPressed: isSubmitting ? null : submit,
          ),
          const SizedBox(height: 16),
          if (!signup)
            Center(
              child: TextButton(
                onPressed: () {},
                child: const Text('Forgot password?'),
              ),
            ),
          Center(
            child: TextButton(
              onPressed: () => setState(() => signup = !signup),
              child: Text(
                signup
                    ? 'Already have an account?  Log In'
                    : "Don't have an account?  Create Account",
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class NoFamilyScreen extends StatelessWidget {
  const NoFamilyScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Welcome to Synchronicity',
      subtitle: "You're not part of a family yet.",
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SoftIllustration(icon: Icons.group_add_outlined),
          const SizedBox(height: 20),
          PrimaryButton(
            label: 'Create a Family',
            onPressed: () => _go(context, const CreateFamilyScreen()),
          ),
          const SizedBox(height: 10),
          SecondaryButton(
            label: 'Join with an invitation',
            onPressed: () => _go(context, const InvitationCodeScreen()),
          ),
          const SizedBox(height: 18),
          const Text(
            'Have an invitation? Open the invitation link your family member sent you.',
            textAlign: TextAlign.center,
            style: AppTypography.body,
          ),
        ],
      ),
    );
  }
}

class InvitationCodeScreen extends StatefulWidget {
  const InvitationCodeScreen({super.key});

  @override
  State<InvitationCodeScreen> createState() => _InvitationCodeScreenState();
}

class _InvitationCodeScreenState extends State<InvitationCodeScreen> {
  final codeController = TextEditingController();
  final familyService = FamilyApiService();
  String? error;
  bool isSubmitting = false;

  @override
  void dispose() {
    codeController.dispose();
    super.dispose();
  }

  String _extractCode(String value) {
    final trimmed = value.trim();
    final marker = '/join/';
    final markerIndex = trimmed.indexOf(marker);
    if (markerIndex == -1) return trimmed;
    return trimmed.substring(markerIndex + marker.length).split('?').first;
  }

  Future<void> continueWithInvitation() async {
    final code = _extractCode(codeController.text);
    if (code.isEmpty) {
      setState(() => error = 'Invitation code or link is required.');
      return;
    }
    setState(() {
      error = null;
      isSubmitting = true;
    });
    try {
      final family = await familyService.validateInvitation(code);
      if (!mounted) return;
      _go(
        context,
        InvitationReviewScreen(
          invitationFamily: family,
          invitationCode: code,
        ),
      );
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isSubmitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Join your family',
      subtitle: 'Paste the invitation link or code your family member shared.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SoftIllustration(icon: Icons.link),
          const SizedBox(height: 18),
          AppField(
            label: 'Invitation link or code',
            hint: 'synchronicity.app/join/…',
            controller: codeController,
            errorText: error,
          ),
          const SizedBox(height: 10),
          PrimaryButton(
            label: isSubmitting ? 'Checking…' : 'Continue',
            onPressed: isSubmitting ? null : continueWithInvitation,
          ),
        ],
      ),
    );
  }
}

class InvitationReviewScreen extends StatelessWidget {
  const InvitationReviewScreen({
    super.key,
    required this.invitationFamily,
    required this.invitationCode,
  });

  final Family invitationFamily;
  final String invitationCode;

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Join ${invitationFamily.name}',
      subtitle: 'You have been invited to join this family on Synchronicity.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SoftIllustration(icon: Icons.people_outline),
          const SizedBox(height: 15),
          AppCard(
            child: Row(
              children: [
                CircleAvatar(
                  backgroundColor: AppColors.softPink,
                  child: Icon(Icons.home_outlined, color: AppColors.deepLavender),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(invitationFamily.name, style: AppTypography.title),
                ),
              ],
            ),
          ),
          const SizedBox(height: 22),
          PrimaryButton(
            label: 'Continue to Sign Up / Log In',
            onPressed: () => _go(
              context,
              SignupLoginScreen(
                invitationFamily: invitationFamily,
                invitationCode: invitationCode,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class CreateFamilyScreen extends StatefulWidget {
  const CreateFamilyScreen({super.key});

  @override
  State<CreateFamilyScreen> createState() => _CreateFamilyScreenState();
}

class _CreateFamilyScreenState extends State<CreateFamilyScreen> {
  final familyNameController = TextEditingController();
  final familyService = FamilyApiService();
  String? error;
  bool isSubmitting = false;

  @override
  void dispose() {
    familyNameController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Create your family',
      subtitle: 'Give your family a little space to call home.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SizedBox(height: 16),
          AppField(
            label: 'Family Name',
            hint: 'The Cozy Circle',
            controller: familyNameController,
            errorText: error,
          ),
          const SizedBox(height: 10),
          PrimaryButton(
            label: isSubmitting ? 'Creating…' : 'Create Family',
            onPressed: isSubmitting ? null : createFamily,
          ),
        ],
      ),
    );
  }

  Future<void> createFamily() async {
    final name = familyNameController.text.trim();
    if (name.isEmpty) {
      setState(() => error = 'Family Name is required.');
      return;
    }
    setState(() {
      error = null;
      isSubmitting = true;
    });
    try {
      final membership = await familyService.createFamily(name);
      if (!mounted || membership.family == null) return;
      final invitation =
          membership.invitation ?? await familyService.getMyInvitation();
      final family = Family(
        id: membership.family!.id,
        name: membership.family!.name,
        invitationLink: invitation.link,
        creatorId: membership.family!.creatorId,
      );
      AppSession.instance.applyBackendMembership(
        family: family,
        admin: membership.role == UserRole.admin,
      );
      _go(
        context,
        FamilyInvitationScreen(family: family),
      );
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isSubmitting = false);
    }
  }
}

class FamilyInvitationScreen extends StatelessWidget {
  const FamilyInvitationScreen({super.key, required this.family});

  final Family family;

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Your family is ready!',
      subtitle: 'Invite the people you want to stay connected with.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SoftIllustration(icon: Icons.link),
          const SizedBox(height: 15),
          Text(family.name, style: AppTypography.title),
          const SizedBox(height: 14),
          AppCard(
            color: AppColors.paleMauve.withValues(alpha: 0.45),
            borderColor: AppColors.lightLavender,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Invitation link', style: AppTypography.label),
                const SizedBox(height: 8),
                Text(
                  family.invitationLink,
                  style: const TextStyle(
                    color: AppColors.deepLavender,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: SecondaryButton(
                        label: 'Copy Link',
                        onPressed: () async {
                          await Clipboard.setData(
                            ClipboardData(text: family.invitationLink),
                          );
                          if (context.mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(content: Text('Link copied')),
                            );
                          }
                        },
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: PrimaryButton(
                        label: 'Share',
                        icon: Icons.share_outlined,
                        onPressed: () => Share.share(family.invitationLink),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                SecondaryButton(
                  label: 'Continue to Timezone Setup',
                  onPressed: () => _go(
                    context,
                    TimezoneSetupScreen(family: family),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class JoinFamilyScreen extends StatefulWidget {
  const JoinFamilyScreen({
    super.key,
    required this.family,
    required this.invitationCode,
  });

  final Family family;
  final String invitationCode;

  @override
  State<JoinFamilyScreen> createState() => _JoinFamilyScreenState();
}

class _JoinFamilyScreenState extends State<JoinFamilyScreen> {
  final familyService = FamilyApiService();
  String? error;
  bool isSubmitting = false;

  Future<void> requestToJoin() async {
    setState(() {
      error = null;
      isSubmitting = true;
    });
    try {
      final request = await familyService.submitJoinRequest(widget.invitationCode);
      if (!mounted) return;
      _go(context, PendingApprovalScreen(family: request.family));
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isSubmitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Join ${widget.family.name}?',
      subtitle: "You're invited to join this family on Synchronicity.",
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SoftIllustration(icon: Icons.people_outline),
          const SizedBox(height: 15),
          AppCard(
            child: Row(
              children: [
                CircleAvatar(
                  backgroundColor: AppColors.softPink,
                  child: Icon(Icons.home_outlined, color: AppColors.deepLavender),
                ),
                SizedBox(width: 12),
                Expanded(
                  child: Text(widget.family.name, style: AppTypography.title),
                ),
              ],
            ),
          ),
          if (error != null) ...[
            const SizedBox(height: 12),
            Text(
              error!,
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.pink),
            ),
          ],
          const SizedBox(height: 22),
          PrimaryButton(
            label: isSubmitting ? 'Sending…' : 'Request to Join',
            onPressed: isSubmitting ? null : requestToJoin,
          ),
          const SizedBox(height: 10),
          SecondaryButton(
            label: 'Not Now',
            onPressed: () => Navigator.pop(context),
          ),
        ],
      ),
    );
  }
}

class PendingApprovalScreen extends StatefulWidget {
  const PendingApprovalScreen({super.key, required this.family});

  final Family family;

  @override
  State<PendingApprovalScreen> createState() => _PendingApprovalScreenState();
}

class _PendingApprovalScreenState extends State<PendingApprovalScreen> {
  final familyService = FamilyApiService();
  JoinRequest? request;
  String? error;

  @override
  void initState() {
    super.initState();
    loadRequest();
  }

  Future<void> loadRequest() async {
    try {
      final lookup = await familyService.getMyJoinRequest();
      if (!mounted) return;
      setState(() {
        request = lookup.request;
        error = lookup.request == null
            ? 'We could not find a join request for this account.'
            : lookup.request!.status == JoinRequestStatus.rejected
                ? 'Your request was rejected by the family admin.'
                : null;
      });
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Waiting for approval',
      subtitle:
          'Your request to join ${widget.family.name} is waiting for the family admin.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SoftIllustration(icon: Icons.hourglass_empty),
          const SizedBox(height: 22),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Row(
                  children: [
                    Icon(Icons.schedule, color: AppColors.deepLavender),
                    SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        "We'll let you know when your request is reviewed.",
                        style: AppTypography.body,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                Text(
                  'Status: ${request == null ? 'CHECKING…' : request!.status.name.toUpperCase()}',
                  style: const TextStyle(
                    color: AppColors.deepLavender,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
          ),
          if (error != null) ...[
            const SizedBox(height: 12),
            Text(
              error!,
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.pink),
            ),
          ],
          const SizedBox(height: 20),
          SecondaryButton(
            label: 'Refresh status',
            onPressed: () => loadRequest(),
          ),
          const SizedBox(height: 10),
          SecondaryButton(
            label: 'Back',
            onPressed: () => Navigator.pop(context),
          ),
        ],
      ),
    );
  }
}

class TimezoneSetupScreen extends StatelessWidget {
  const TimezoneSetupScreen({super.key, required this.family});

  final Family family;

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Set up your timezone',
      subtitle:
          'Synchronicity uses your timezone to understand when your family is awake and available.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SoftIllustration(icon: Icons.public),
          const SizedBox(height: 15),
          PrimaryButton(
            label: 'Choose Manually',
            onPressed: () => _go(
              context,
              TimezoneSelectionScreen(family: family),
            ),
          ),
          const SizedBox(height: 20),
          const Text(
            'Your timezone helps us coordinate family time. You can change it later in Settings.',
            textAlign: TextAlign.center,
            style: AppTypography.body,
          ),
        ],
      ),
    );
  }
}

class DetectedTimezoneScreen extends StatelessWidget {
  const DetectedTimezoneScreen({super.key, required this.family});

  final Family family;

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Detected timezone',
      subtitle: 'We detected your timezone as',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SizedBox(height: 20),
          AppCard(
            child: Center(
              child: Text(
                AppSession.instance.timezone,
                style: AppTypography.title,
              ),
            ),
          ),
          const SizedBox(height: 22),
          PrimaryButton(
            label: 'Confirm',
            onPressed: () => _go(
              context,
              FamilyDashboardScreen(
                family: family,
                isAdmin: AppSession.instance.isAdmin,
              ),
            ),
          ),
          const SizedBox(height: 10),
          SecondaryButton(label: 'Change', onPressed: () {}),
        ],
      ),
    );
  }
}

class TimezoneSelectionScreen extends StatefulWidget {
  const TimezoneSelectionScreen({super.key, required this.family});

  final Family family;

  @override
  State<TimezoneSelectionScreen> createState() => _TimezoneSelectionState();
}

class _TimezoneSelectionState extends State<TimezoneSelectionScreen> {
  static const timezones = [
    'UTC',
    'Asia/Kolkata',
    'Asia/Dubai',
    'Africa/Nairobi',
    'Europe/London',
    'America/New_York',
    'America/Los_Angeles',
    'Australia/Sydney',
  ];

  late String selectedTimezone = AppSession.instance.timezone;
  final familyService = FamilyApiService();
  String? error;
  bool isSubmitting = false;

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Choose your timezone',
      subtitle: 'Select the timezone you use most often.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          AppCard(
            padding: EdgeInsets.zero,
            child: Column(
              children: [
                for (final timezone in timezones)
                  RadioListTile<String>(
                    value: timezone,
                    groupValue: selectedTimezone,
                    title: Text(timezone, style: AppTypography.label),
                    activeColor: AppColors.primaryLavender,
                    onChanged: (value) {
                      if (value != null) {
                        setState(() => selectedTimezone = value);
                      }
                    },
                  ),
              ],
            ),
          ),
          const SizedBox(height: 20),
          if (error != null)
            Text(error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
          PrimaryButton(
            label: isSubmitting ? 'Saving…' : 'Continue',
            onPressed: isSubmitting ? null : saveTimezone,
          ),
        ],
      ),
    );
  }

  Future<void> saveTimezone() async {
    setState(() {
      error = null;
      isSubmitting = true;
    });
    try {
      final result = await familyService.updateMyAvailability(
        currentTimezone: selectedTimezone,
        homeTimezone: selectedTimezone,
      );
      if (!mounted) return;
      AppSession.instance.timezone = result.currentTimezone;
      AppSession.instance.availability = result.availability;
      if (!result.timezoneSetupCompleted) {
        setState(() => error = 'The backend did not confirm timezone setup. Please try again.');
        return;
      }
      _go(
        context,
        FamilyDashboardScreen(
          family: widget.family,
          isAdmin: AppSession.instance.isAdmin,
        ),
      );
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isSubmitting = false);
    }
  }
}

class FamilyDashboardScreen extends StatefulWidget {
  const FamilyDashboardScreen({
    super.key,
    required this.family,
    required this.isAdmin,
  });

  final Family family;
  final bool isAdmin;

  @override
  State<FamilyDashboardScreen> createState() => _FamilyDashboardScreenState();
}

class _FamilyDashboardScreenState extends State<FamilyDashboardScreen> {
  final familyService = FamilyApiService();
  final realtimeService = FamilyRealtimeService();
  StreamSubscription<RealtimeAvailabilityEvent>? realtimeSubscription;
  StreamSubscription<FamilyRealtimeStatus>? realtimeStatusSubscription;
  List<BackendFamilyMember> members = const [];
  HarmonyRecommendationsResult? recommendations;
  PredictionResult? predictions;
  CalendarConnectionStatus? calendarStatus;
  String? error;
  bool isLoading = true;
  FamilyRealtimeStatus realtimeStatus = FamilyRealtimeStatus.connecting;

  @override
  void initState() {
    super.initState();
    loadMembers();
    realtimeSubscription = realtimeService.events.listen(_applyRealtimeEvent);
    realtimeStatusSubscription = realtimeService.status.listen((status) {
      if (mounted) setState(() => realtimeStatus = status);
      if (status == FamilyRealtimeStatus.connected && mounted) {
        loadMembers();
      }
    });
    realtimeService.connect();
  }

  @override
  void dispose() {
    realtimeSubscription?.cancel();
    realtimeStatusSubscription?.cancel();
    realtimeService.dispose();
    super.dispose();
  }

  AvailabilityStatus _parseRealtimeAvailability(String value) {
    switch (value) {
      case 'BUSY':
        return AvailabilityStatus.busy;
      case 'MAYBE':
        return AvailabilityStatus.maybe;
      default:
        return AvailabilityStatus.available;
    }
  }

  void _applyRealtimeEvent(RealtimeAvailabilityEvent event) {
    if (!mounted) return;
    final index = members.indexWhere((member) => member.userId == event.userId);
    if (index == -1) return;
    setState(() {
      final updated = members[index].copyWith(
        name: event.name,
        currentTimezone: event.currentTimezone,
        availability: _parseRealtimeAvailability(event.availability),
        emergencyBusy: event.emergencyBusy,
      );
      final next = [...members];
      next[index] = updated;
      members = next;
    });
    _refreshRecommendations();
  }

  Future<void> _refreshRecommendations() async {
    try {
      final result = await familyService.getHarmonyRecommendations();
      final predictionResult = await familyService.getFamilyPredictions();
      if (mounted) {
        setState(() {
          recommendations = result;
          predictions = predictionResult;
        });
      }
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    }
  }

  Future<void> loadMembers() async {
    setState(() {
      isLoading = true;
      error = null;
    });
    try {
      final status = await familyService.getCalendarStatus();
      final result = await familyService.getFamilyMembers();
      if (!mounted) return;
      AppSession.instance.calendarConnection = status;
      setState(() {
        calendarStatus = status;
        members = result.members;
      });
      try {
        final recommendationResult = await familyService.getHarmonyRecommendations();
        final predictionResult = await familyService.getFamilyPredictions();
        if (mounted) {
          setState(() {
            recommendations = recommendationResult;
            predictions = predictionResult;
          });
        }
      } on AuthApiException catch (exception) {
        if (mounted) setState(() => error = exception.message);
      }
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isLoading = false);
    }
  }

  String availabilityLabel(AvailabilityStatus availability) {
    switch (availability) {
      case AvailabilityStatus.available:
        return 'AVAILABLE';
      case AvailabilityStatus.maybe:
        return 'MAYBE';
      case AvailabilityStatus.busy:
        return 'BUSY';
    }
  }

  String effectiveStatus(BackendFamilyMember member) {
    if (member.emergencyBusy) return 'EMERGENCY BUSY';
    return availabilityLabel(member.availability);
  }

  String memberDetail(BackendFamilyMember member) {
    final role = member.role == UserRole.admin ? 'Admin' : 'Member';
    final calendar = member.googleCalendarConnected ? 'Calendar connected' : 'Manual availability';
    return '$role · $calendar';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 14, 20, 28),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      'Good evening, ${AppSession.instance.userName}',
                      style: AppTypography.title,
                    ),
                  ),
                  IconButton(
                    onPressed: () => _go(
                      context,
                      SettingsScreen(isAdmin: widget.isAdmin),
                    ),
                    icon: const Icon(
                      Icons.settings_outlined,
                      color: AppColors.deepLavender,
                    ),
                  ),
                ],
              ),
              Text(widget.family.name, style: AppTypography.body),
              Text(
                realtimeStatus == FamilyRealtimeStatus.connected
                    ? 'Live family updates connected'
                    : realtimeStatus == FamilyRealtimeStatus.reconnecting
                        ? 'Reconnecting to live family updates…'
                        : 'Connecting to live family updates…',
                style: AppTypography.label,
              ),
              const SizedBox(height: 22),
              const SectionLabel('Your family'),
              if (error != null)
                Text(error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
              AppCard(
                child: isLoading
                    ? const Center(child: CircularProgressIndicator())
                    : members.isEmpty
                        ? const Text(
                            'No other family members yet.',
                            style: AppTypography.body,
                          )
                        : Column(
                            children: [
                              for (final member in members)
                                MemberRow(
                                  name: member.name,
                                  time: member.currentTimezone,
                                  status: effectiveStatus(member),
                                  detail: memberDetail(member),
                                ),
                              if (members.length == 1)
                                const Align(
                                  alignment: Alignment.centerLeft,
                                  child: Text(
                                    'No other family members yet.',
                                    style: AppTypography.body,
                                  ),
                                ),
                            ],
                          ),
              ),
              const SizedBox(height: 18),
              const SectionLabel('AI availability predictions'),
              AvailabilityPredictionsCard(result: predictions),
              const SizedBox(height: 18),
              const SectionLabel('Best times to connect'),
              HarmonyRecommendationsCard(result: recommendations),
              const SizedBox(height: 18),
              SecondaryButton(
                label: 'Refresh family status',
                onPressed: () => loadMembers(),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class HarmonySheet extends StatelessWidget {
  const HarmonySheet({super.key, this.result});

  final HarmonyRecommendationsResult? result;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(22, 18, 22, 30),
      child: HarmonyRecommendationsCard(result: result),
    );
  }
}

class AdminJoinRequestsScreen extends StatefulWidget {
  const AdminJoinRequestsScreen({super.key});

  @override
  State<AdminJoinRequestsScreen> createState() => _AdminJoinRequestsScreenState();
}

class _AdminJoinRequestsScreenState extends State<AdminJoinRequestsScreen> {
  final familyService = FamilyApiService();
  List<AdminJoinRequest> requests = const [];
  String? error;
  bool isLoading = true;
  int? busyRequestId;

  @override
  void initState() {
    super.initState();
    loadRequests();
  }

  Future<void> loadRequests() async {
    setState(() {
      isLoading = true;
      error = null;
    });
    try {
      final result = await familyService.getPendingJoinRequests();
      if (!mounted) return;
      setState(() => requests = result.requests);
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isLoading = false);
    }
  }

  Future<void> reviewRequest(AdminJoinRequest request, {required bool accept}) async {
    setState(() => busyRequestId = request.id);
    try {
      if (accept) {
        await familyService.acceptJoinRequest(request.id);
      } else {
        await familyService.rejectJoinRequest(request.id);
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(accept ? 'Member accepted' : 'Request rejected')),
      );
      await loadRequests();
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => busyRequestId = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Pending Join Requests',
      subtitle: 'Review real requests for your family.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (error != null)
            Text(error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
          if (isLoading)
            const Center(child: CircularProgressIndicator())
          else if (requests.isEmpty)
            const AppCard(child: Text('No pending join requests.', style: AppTypography.body))
          else
            ...requests.map(
              (request) => Padding(
                padding: const EdgeInsets.only(bottom: 14),
                child: AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(request.userName, style: AppTypography.title),
                      const SizedBox(height: 4),
                      Text(request.userEmail, style: AppTypography.body),
                      Text('Requested ${request.family.name}', style: AppTypography.body),
                      const SizedBox(height: 14),
                      Row(
                        children: [
                          Expanded(
                            child: PrimaryButton(
                              label: busyRequestId == request.id ? 'Working…' : 'Accept',
                              onPressed: busyRequestId == request.id
                                  ? null
                                  : () => reviewRequest(request, accept: true),
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: SecondaryButton(
                              label: 'Reject',
                              onPressed: busyRequestId == request.id
                                  ? null
                                  : () => reviewRequest(request, accept: false),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            ),
          const SizedBox(height: 6),
          SecondaryButton(label: 'Refresh', onPressed: () => loadRequests()),
        ],
      ),
    );
  }
}

class ManageMembersScreen extends StatefulWidget {
  const ManageMembersScreen({super.key});

  @override
  State<ManageMembersScreen> createState() => _ManageMembersScreenState();
}

class _ManageMembersScreenState extends State<ManageMembersScreen> {
  final familyService = FamilyApiService();
  List<BackendFamilyMember> members = const [];
  String? error;
  bool isLoading = true;
  int? busyUserId;

  @override
  void initState() {
    super.initState();
    loadMembers();
  }

  Future<void> loadMembers() async {
    setState(() {
      isLoading = true;
      error = null;
    });
    try {
      final result = await familyService.getFamilyMembers();
      if (!mounted) return;
      setState(() => members = result.members);
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isLoading = false);
    }
  }

  Future<void> removeMember(BackendFamilyMember member) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Remove member?'),
        content: Text('Remove ${member.name} from this family?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            child: const Text('Remove'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    setState(() => busyUserId = member.userId);
    try {
      await familyService.removeFamilyMember(member.userId);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('${member.name} removed')),
      );
      await loadMembers();
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => busyUserId = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Manage Members',
      subtitle: 'View and manage members of your family.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (error != null)
            Text(error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
          if (isLoading)
            const Center(child: CircularProgressIndicator())
          else
            AppCard(
              child: Column(
                children: [
                  for (final member in members)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: CircleAvatar(
                        backgroundColor: AppColors.softPink,
                        child: Text(member.name.substring(0, 1).toUpperCase()),
                      ),
                      title: Text(member.name, style: AppTypography.section),
                      subtitle: Text(member.email, style: AppTypography.body),
                      trailing: member.role == UserRole.admin
                          ? const Text('ADMIN', style: AppTypography.label)
                          : TextButton(
                              onPressed: busyUserId == member.userId
                                  ? null
                                  : () => removeMember(member),
                              child: Text(
                                busyUserId == member.userId ? 'Removing…' : 'Remove',
                              ),
                            ),
                    ),
                ],
              ),
            ),
          const SizedBox(height: 14),
          SecondaryButton(label: 'Refresh', onPressed: () => loadMembers()),
        ],
      ),
    );
  }
}

class AvailabilitySettingsScreen extends StatefulWidget {
  const AvailabilitySettingsScreen({super.key});

  @override
  State<AvailabilitySettingsScreen> createState() => _AvailabilitySettingsState();
}

class _AvailabilitySettingsState extends State<AvailabilitySettingsScreen> {
  static const timezones = [
    'UTC',
    'Asia/Kolkata',
    'Asia/Dubai',
    'Africa/Nairobi',
    'Europe/London',
    'America/New_York',
    'America/Los_Angeles',
    'Australia/Sydney',
  ];

  final familyService = FamilyApiService();
  String selectedTimezone = 'UTC';
  AvailabilityStatus selectedAvailability = AvailabilityStatus.available;
  int? sleepStartMinutes;
  int? sleepEndMinutes;
  String? error;
  bool isLoading = true;
  bool isSaving = false;

  @override
  void initState() {
    super.initState();
    loadAvailability();
  }

  Future<void> loadAvailability() async {
    try {
      final result = await familyService.getMyAvailability();
      if (!mounted) return;
      setState(() {
        selectedTimezone = result.currentTimezone;
        selectedAvailability = result.availability;
        sleepStartMinutes = result.sleepStartMinutes;
        sleepEndMinutes = result.sleepEndMinutes;
      });
      AppSession.instance.sleepStartMinutes = result.sleepStartMinutes;
      AppSession.instance.sleepEndMinutes = result.sleepEndMinutes;
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isLoading = false);
    }
  }

  String availabilityLabel(AvailabilityStatus availability) {
    switch (availability) {
      case AvailabilityStatus.available:
        return 'AVAILABLE';
      case AvailabilityStatus.maybe:
        return 'MAYBE';
      case AvailabilityStatus.busy:
        return 'BUSY';
    }
  }

  String formatSleepTime(int minutes) {
    final hour = (minutes ~/ 60) % 24;
    final minute = minutes % 60;
    final suffix = hour >= 12 ? 'PM' : 'AM';
    final displayHour = hour % 12 == 0 ? 12 : hour % 12;
    return '$displayHour:${minute.toString().padLeft(2, '0')} $suffix';
  }

  String sleepScheduleLabel() {
    final start = sleepStartMinutes ?? 22 * 60;
    final end = sleepEndMinutes ?? 7 * 60;
    final fallback = sleepStartMinutes == null || sleepEndMinutes == null ? ' (default)' : '';
    return '${formatSleepTime(start)} – ${formatSleepTime(end)}$fallback';
  }

  Future<void> pickSleepStart() async {
    final value = sleepStartMinutes ?? 22 * 60;
    final picked = await showTimePicker(
      context: context,
      initialTime: TimeOfDay(hour: value ~/ 60, minute: value % 60),
    );
    if (picked != null && mounted) {
      setState(() => sleepStartMinutes = picked.hour * 60 + picked.minute);
    }
  }

  Future<void> pickSleepEnd() async {
    final value = sleepEndMinutes ?? 7 * 60;
    final picked = await showTimePicker(
      context: context,
      initialTime: TimeOfDay(hour: value ~/ 60, minute: value % 60),
    );
    if (picked != null && mounted) {
      setState(() => sleepEndMinutes = picked.hour * 60 + picked.minute);
    }
  }

  Future<void> save() async {
    setState(() {
      error = null;
      isSaving = true;
    });
    try {
      final result = await familyService.updateMyAvailability(
        currentTimezone: selectedTimezone,
        availability: selectedAvailability,
        sleepStartMinutes: sleepStartMinutes ?? 22 * 60,
        sleepEndMinutes: sleepEndMinutes ?? 7 * 60,
      );
      if (!mounted) return;
      AppSession.instance.timezone = result.currentTimezone;
      AppSession.instance.availability = result.availability;
      AppSession.instance.sleepStartMinutes = result.sleepStartMinutes;
      AppSession.instance.sleepEndMinutes = result.sleepEndMinutes;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Availability settings saved')),
      );
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isSaving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Your availability',
      subtitle: 'Keep your family view up to date from any location.',
      child: isLoading
          ? const Center(child: CircularProgressIndicator())
          : Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SectionLabel('CURRENT TIMEZONE'),
                AppCard(
                  padding: EdgeInsets.zero,
                  child: Column(
                    children: [
                      for (final timezone in timezones)
                        RadioListTile<String>(
                          value: timezone,
                          groupValue: selectedTimezone,
                          title: Text(timezone, style: AppTypography.label),
                          activeColor: AppColors.primaryLavender,
                          onChanged: (value) {
                            if (value != null) setState(() => selectedTimezone = value);
                          },
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 18),
                const SectionLabel('AVAILABILITY'),
                AppCard(
                  padding: EdgeInsets.zero,
                  child: Column(
                    children: [
                      for (final availability in AvailabilityStatus.values)
                        RadioListTile<AvailabilityStatus>(
                          value: availability,
                          groupValue: selectedAvailability,
                          title: Text(availabilityLabel(availability), style: AppTypography.label),
                          activeColor: AppColors.primaryLavender,
                          onChanged: (value) {
                            if (value != null) setState(() => selectedAvailability = value);
                          },
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 18),
                const SectionLabel('SLEEP SCHEDULE'),
                AppCard(
                  padding: EdgeInsets.zero,
                  child: Column(
                    children: [
                      ListTile(
                        title: const Text('Bedtime', style: AppTypography.label),
                        subtitle: Text(formatSleepTime(sleepStartMinutes ?? 22 * 60), style: AppTypography.body),
                        trailing: const Icon(Icons.chevron_right, color: AppColors.secondaryText),
                        onTap: isSaving ? null : pickSleepStart,
                      ),
                      ListTile(
                        title: const Text('Wake-up time', style: AppTypography.label),
                        subtitle: Text(formatSleepTime(sleepEndMinutes ?? 7 * 60), style: AppTypography.body),
                        trailing: const Icon(Icons.chevron_right, color: AppColors.secondaryText),
                        onTap: isSaving ? null : pickSleepEnd,
                      ),
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 0, 16, 14),
                        child: Text(
                          'Saved schedule: ${sleepScheduleLabel()}. Overnight schedules are supported.',
                          style: AppTypography.body,
                        ),
                      ),
                    ],
                  ),
                ),
                if (error != null) ...[
                  const SizedBox(height: 10),
                  Text(error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
                ],
                const SizedBox(height: 18),
                PrimaryButton(
                  label: isSaving ? 'Saving…' : 'Save changes',
                  onPressed: isSaving ? null : save,
                ),
              ],
            ),
    );
  }
}

class CalendarSettingsScreen extends StatefulWidget {
  const CalendarSettingsScreen({super.key});

  @override
  State<CalendarSettingsScreen> createState() => _CalendarSettingsState();
}

class _CalendarSettingsState extends State<CalendarSettingsScreen>
    with WidgetsBindingObserver {
  final familyService = FamilyApiService();
  CalendarConnectionStatus? calendarStatus;
  FreeBusyResult? freeBusy;
  bool emergencyBusy = false;
  bool isLoading = true;
  bool isWorking = false;
  String? error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    loadCalendar();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && mounted && !isWorking) {
      loadCalendar();
    }
  }

  Future<void> loadCalendar() async {
    setState(() {
      isLoading = true;
      error = null;
    });
    try {
      final status = await familyService.getCalendarStatus();
      if (!mounted) return;
      AppSession.instance.calendarConnection = status;
      setState(() => calendarStatus = status);
      final emergency = await familyService.getEmergencyStatus();
      FreeBusyResult? busy;
      if (status.connected) {
        try {
          busy = await familyService.getFreeBusy();
        } on AuthApiException catch (exception) {
          if (mounted) setState(() => error = exception.message);
        }
      }
      if (!mounted) return;
      setState(() {
        emergencyBusy = emergency.emergencyBusy;
        freeBusy = busy;
      });
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isLoading = false);
    }
  }

  Future<void> connect() async {
    setState(() {
      isWorking = true;
      error = null;
    });
    try {
      final authorizationUrl = await familyService.startCalendarConnect();
      final launched = await launchUrl(
        Uri.parse(authorizationUrl),
        mode: LaunchMode.externalApplication,
      );
      if (!launched && mounted) {
        setState(() => error = 'Unable to open Google authorization.');
      }
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isWorking = false);
    }
  }

  Future<void> disconnect() async {
    setState(() {
      isWorking = true;
      error = null;
    });
    try {
      await familyService.disconnectCalendar();
      if (!mounted) return;
      const disconnected = CalendarConnectionStatus(connected: false);
      AppSession.instance.calendarConnection = disconnected;
      setState(() {
        calendarStatus = disconnected;
        freeBusy = null;
      });
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isWorking = false);
    }
  }

  Future<void> toggleEmergency() async {
    setState(() {
      isWorking = true;
      error = null;
    });
    try {
      final result = await familyService.updateEmergencyStatus(!emergencyBusy);
      if (!mounted) return;
      setState(() => emergencyBusy = result.emergencyBusy);
    } on AuthApiException catch (exception) {
      if (mounted) setState(() => error = exception.message);
    } finally {
      if (mounted) setState(() => isWorking = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final connected = calendarStatus?.connected ?? false;
    return AppPage(
      title: 'Calendar',
      subtitle: 'Use optional calendar free/busy information alongside manual availability.',
      child: isLoading
          ? const Center(child: CircularProgressIndicator())
          : Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text('Google Calendar', style: AppTypography.title),
                      const SizedBox(height: 8),
                      Text(
                        connected
                            ? 'Connected${calendarStatus?.accountIdentifier == null ? '' : ' · ${calendarStatus!.accountIdentifier}'}. Synchronicity can read free/busy intervals only.'
                            : 'Not connected. Your family coordination continues using manual availability.',
                        style: AppTypography.body,
                      ),
                      const SizedBox(height: 14),
                      if (!connected)
                        PrimaryButton(
                          label: isWorking ? 'Opening…' : 'Connect Google Calendar',
                          onPressed: isWorking ? null : connect,
                        )
                      else ...[
                        if (freeBusy != null)
                          Text(
                            '${freeBusy!.busyIntervals.length} busy interval(s) in the next 7 days',
                            style: AppTypography.label,
                          ),
                        const SizedBox(height: 10),
                        SecondaryButton(
                          label: isWorking ? 'Refreshing…' : 'Refresh Calendar Availability',
                          onPressed: isWorking ? null : loadCalendar,
                        ),
                        const SizedBox(height: 8),
                        SecondaryButton(
                          label: isWorking ? 'Working…' : 'Disconnect Google Calendar',
                          onPressed: isWorking ? null : disconnect,
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text('Emergency Busy / Not Available', style: AppTypography.title),
                      const SizedBox(height: 8),
                      const Text(
                        'This Synchronicity override takes priority over calendar and manual availability. It does not create a Google Calendar event.',
                        style: AppTypography.body,
                      ),
                      const SizedBox(height: 12),
                      PrimaryButton(
                        label: emergencyBusy ? 'Turn Emergency Busy Off' : 'Turn Emergency Busy On',
                        onPressed: isWorking ? null : toggleEmergency,
                      ),
                    ],
                  ),
                ),
                if (error != null) ...[
                  const SizedBox(height: 12),
                  Text(error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
                ],
              ],
            ),
    );
  }
}

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key, this.isAdmin = false});

  final bool isAdmin;

  @override
  Widget build(BuildContext context) {
    final sections = <String, List<String>>{
      'PROFILE': [
        'Name · ${AppSession.instance.userName}',
        'Email · ${AppSession.instance.userEmail}',
      ],
      'YOUR TIME': [
        'Timezone · ${AppSession.instance.timezone}',
        'Current timezone · ${AppSession.instance.timezone}',
      ],
      'AVAILABILITY': [
        'Availability · ${AppSession.instance.availability.name.toUpperCase()}',
        'Sleep schedule · ${_formatSleepSummary()}',
      ],
      'CALENDAR': [
        'Google Calendar',
      ],
      'CALL PREFERENCES': [
        'Preferred call duration · 20 minutes',
        'Preferred calling times · Evenings',
        'Start Family Call',
      ],
      'NOTIFICATIONS': ['Notifications · On', 'Notification Center'],
      'FAMILY': [
        'Family Information · ${AppSession.instance.family?.name ?? 'No family yet'}',
        'Invite Family Members · Share an invitation',
        'Scheduling proposals',
      ],
    };
    if (isAdmin) {
      sections['ADMIN'] = [
        'Pending Join Requests',
        'Manage Members',
      ];
    }

    return AppPage(
      title: 'Settings',
      subtitle: 'Make Synchronicity feel right for you.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final section in sections.entries)
            Padding(
              padding: const EdgeInsets.only(bottom: 18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SectionLabel(section.key),
                  AppCard(
                    child: Column(
                      children: [
                        for (final item in section.value)
                          ListTile(
                            contentPadding: EdgeInsets.zero,
                            onTap: isAdmin &&
                                    item == 'Invite Family Members · Share an invitation'
                                ? () => _go(
                                      context,
                                      FamilyInvitationScreen(
                                        family: AppSession.instance.family!,
                                      ),
                                    )
                                : isAdmin && item == 'Pending Join Requests'
                                    ? () => _go(
                                          context,
                                          const AdminJoinRequestsScreen(),
                                        )
                                    : isAdmin && item == 'Manage Members'
                                        ? () => _go(
                                              context,
                                              const ManageMembersScreen(),
                                            )
                                : item == 'Notifications · On'
                                    ? () => _go(
                                          context,
                                          const NotificationPreferencesScreen(),
                                        )
                                : item == 'Notification Center'
                                    ? () => _go(
                                          context,
                                          const NotificationCenterScreen(),
                                        )
                                : item == 'Scheduling proposals'
                                    ? () => _go(
                                          context,
                                          const SchedulingProposalsScreen(),
                                        )
                                : item == 'Start Family Call'
                                    ? () => _go(
                                          context,
                                          FamilyCallScreen(family: AppSession.instance.family!, startCall: true),
                                        )
                                : item == 'Google Calendar'
                                    ? () => _go(
                                          context,
                                          const CalendarSettingsScreen(),
                                        )
                            : item.startsWith('Timezone ·') ||
                                                item.startsWith('Current timezone ·') ||
                                                item.startsWith('Availability ·') ||
                                                item.startsWith('Sleep schedule ·')
                                            ? () => _go(
                                                  context,
                                                  const AvailabilitySettingsScreen(),
                                                )
                                            : null,
                            leading: const Icon(
                              Icons.circle_outlined,
                              color: AppColors.secondaryLavender,
                              size: 20,
                            ),
                            title: Text(item, style: AppTypography.label),
                            trailing: const Icon(
                              Icons.chevron_right,
                              color: AppColors.secondaryText,
                            ),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          const SizedBox(height: 4),
          SecondaryButton(
            label: 'Log out',
            onPressed: () async {
              await NotificationService().unregisterCurrentDevice();
              await AuthApiService().signOut();
              AppSession.instance.clear();
              if (!context.mounted) return;
              Navigator.of(context).pushAndRemoveUntil(
                MaterialPageRoute<void>(builder: (_) => const WelcomeScreen()),
                (_) => false,
              );
            },
          ),
        ],
      ),
    );
  }
}

class PreCallScreen extends StatelessWidget {
  const PreCallScreen({
    super.key,
    required this.family,
    this.participants = const [],
  });

  final Family family;
  final List<FamilyMember> participants;

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Family Call',
      subtitle: family.name,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SoftIllustration(icon: Icons.videocam_outlined),
          const AppCard(
            child: ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(
                Icons.calendar_today_outlined,
                color: AppColors.deepLavender,
              ),
              title: Text(
                'Saturday · 7:30 PM',
                style: AppTypography.section,
              ),
              subtitle: Text('20 minutes', style: AppTypography.body),
            ),
          ),
          const SizedBox(height: 20),
          const SectionLabel('Joining your call'),
          AppCard(
            child: Column(
              children: [
                for (final member in participants)
                  MemberRow(
                    name: member.name,
                    time: member.time,
                    status: 'Joining',
                  ),
              ],
            ),
          ),
          const SizedBox(height: 22),
          PrimaryButton(
            label: 'Join Family Call',
            icon: Icons.videocam_outlined,
            onPressed: () => _go(
              context,
              FamilyCallScreen(family: family, startCall: true),
            ),
          ),
          const SizedBox(height: 10),
          SecondaryButton(
            label: 'Not Now',
            onPressed: () => Navigator.pop(context),
          ),
        ],
      ),
    );
  }
}
