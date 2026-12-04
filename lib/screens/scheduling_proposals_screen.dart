import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../services/auth_api_service.dart';
import '../services/family_api_service.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class SchedulingProposalsScreen extends StatefulWidget {
  const SchedulingProposalsScreen({super.key});

  @override
  State<SchedulingProposalsScreen> createState() => _SchedulingProposalsScreenState();
}

class _SchedulingProposalsScreenState extends State<SchedulingProposalsScreen> {
  final _api = FamilyApiService();
  List<SchedulingProposalSummary> _proposals = const [];
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() { _loading = true; _error = null; });
    try {
      final proposals = await _api.getSchedulingProposals();
      if (mounted) setState(() => _proposals = proposals);
    } on AuthApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _run(Future<SchedulingProposalSummary> Function() operation) async {
    try {
      await operation();
      await _load();
    } on AuthApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    }
  }

  String _window(SchedulingProposalSummary proposal) {
    final start = proposal.recommendation.start.toLocal();
    final end = proposal.recommendation.end.toLocal();
    return '${start.year}-${start.month.toString().padLeft(2, '0')}-${start.day.toString().padLeft(2, '0')} '
        '${start.hour.toString().padLeft(2, '0')}:${start.minute.toString().padLeft(2, '0')}–'
        '${end.hour.toString().padLeft(2, '0')}:${end.minute.toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Scheduling proposals',
      subtitle: 'Review and revalidate family meeting times.',
      child: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Column(children: [Text(_error!, style: const TextStyle(color: AppColors.pink)), const SizedBox(height: 12), PrimaryButton(label: 'Try again', onPressed: _load)])
              : _proposals.isEmpty
                  ? const AppCard(child: Text('No scheduling proposals yet.', style: AppTypography.body))
                  : Column(
                      children: [
                        for (final proposal in _proposals)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 12),
                            child: AppCard(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  Text(_window(proposal), style: AppTypography.title),
                                  const SizedBox(height: 6),
                                  Text('Status: ${proposal.status}', style: AppTypography.label),
                                  if (proposal.invalidReason != null) Text(proposal.invalidReason!, style: const TextStyle(color: AppColors.pink)),
                                  const SizedBox(height: 10),
                                  if (proposal.status == 'PROPOSED' || proposal.status == 'READY')
                                    Row(
                                      children: [
                                        Expanded(child: OutlinedButton(onPressed: () => _run(() => _api.respondToSchedulingProposal(proposalId: proposal.id, response: 'DECLINE')), child: const Text('Decline'))),
                                        const SizedBox(width: 8),
                                        Expanded(child: ElevatedButton(onPressed: () => _run(() => _api.respondToSchedulingProposal(proposalId: proposal.id, response: 'ACCEPT')), child: const Text('Accept'))),
                                      ],
                                    ),
                                  if (proposal.status == 'READY') ...[
                                    const SizedBox(height: 8),
                                    TextButton(onPressed: () => _run(() => _api.confirmSchedulingProposal(proposal.id)), child: const Text('Confirm after revalidation')),
                                  ],
                                  if (proposal.status == 'PROPOSED' || proposal.status == 'READY')
                                    TextButton(onPressed: () => _run(() => _api.cancelSchedulingProposal(proposal.id)), child: const Text('Cancel proposal')),
                                ],
                              ),
                            ),
                          ),
                      ],
                    ),
    );
  }
}
