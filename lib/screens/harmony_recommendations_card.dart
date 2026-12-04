import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../services/auth_api_service.dart';
import '../services/family_api_service.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class HarmonyRecommendationsCard extends StatefulWidget {
  const HarmonyRecommendationsCard({super.key, required this.result});

  final HarmonyRecommendationsResult? result;

  @override
  State<HarmonyRecommendationsCard> createState() => _HarmonyRecommendationsCardState();
}

class _HarmonyRecommendationsCardState extends State<HarmonyRecommendationsCard> {
  final _api = FamilyApiService();
  bool _submitting = false;

  String _window(HarmonyCandidate candidate) {
    final start = candidate.start.toLocal();
    final end = candidate.end.toLocal();
    String two(int value) => value.toString().padLeft(2, '0');
    return '${start.year}-${two(start.month)}-${two(start.day)}  '
        '${two(start.hour)}:${two(start.minute)}–${two(end.hour)}:${two(end.minute)}';
  }

  Future<void> _propose(HarmonyCandidate candidate) async {
    setState(() => _submitting = true);
    try {
      final run = await _api.createHarmonyRun(timeMin: widget.result!.timeMin, timeMax: widget.result!.timeMax);
      final persisted = run.recommendations.firstWhere(
        (item) => item.start.toUtc() == candidate.start.toUtc() && item.end.toUtc() == candidate.end.toUtc(),
        orElse: () => throw const AuthApiException('This recommendation is no longer available. Refresh and try again.'),
      );
      await _api.createSchedulingProposal(runId: run.runId, recommendationId: persisted.id);
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Proposal sent to your family.')));
    } on AuthApiException catch (error) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final current = widget.result;
    if (current == null) {
      return const AppCard(child: Center(child: CircularProgressIndicator()));
    }
    if (!current.complete) {
      return AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Availability is incomplete', style: AppTypography.title),
            const SizedBox(height: 8),
            Text(
              current.unavailableReason ?? 'Calendar data is not available for every family member.',
              style: AppTypography.body,
            ),
          ],
        ),
      );
    }
    if (current.candidates.isEmpty) {
      return const AppCard(
        child: Text(
          'No common time windows matched the current availability and sleep constraints.',
          style: AppTypography.body,
        ),
      );
    }
    return Column(
      children: [
        for (final candidate in current.candidates.take(3))
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(_window(candidate), style: AppTypography.title),
                      ),
                      Text(
                        '${candidate.harmonyScore.toStringAsFixed(0)}',
                        style: const TextStyle(
                          color: AppColors.deepLavender,
                          fontSize: 22,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '${candidate.availableMembers}/${candidate.totalMembers} available · ${candidate.timezones.join(', ')}',
                    style: AppTypography.label,
                  ),
                  const SizedBox(height: 10),
                  for (final reason in candidate.explanation)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 4),
                      child: Text('• $reason', style: AppTypography.body),
                    ),
                  for (final note in candidate.predictionSummary)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 4),
                      child: Text('• AI note: $note', style: const TextStyle(color: AppColors.deepLavender, fontSize: 12)),
                    ),
                  if (candidate.conflicts.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text(
                      candidate.conflicts.join(' · '),
                      style: const TextStyle(color: AppColors.pink, fontSize: 12),
                    ),
                  ],
                  const SizedBox(height: 10),
                  Align(
                    alignment: Alignment.centerRight,
                    child: TextButton.icon(
                      onPressed: _submitting ? null : () => _propose(candidate),
                      icon: const Icon(Icons.send_outlined),
                      label: Text(_submitting ? 'Sending…' : 'Propose this time'),
                    ),
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}
