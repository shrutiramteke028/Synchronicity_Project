import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class AvailabilityPredictionsCard extends StatelessWidget {
  const AvailabilityPredictionsCard({super.key, required this.result});

  final PredictionResult? result;

  String _status(String value) => value[0] + value.substring(1).toLowerCase();

  String _time(AvailabilityPrediction prediction) {
    final local = prediction.intervalStart.toLocal();
    final hour = local.hour % 12 == 0 ? 12 : local.hour % 12;
    final suffix = local.hour >= 12 ? 'PM' : 'AM';
    return '${local.month}/${local.day} · $hour:${local.minute.toString().padLeft(2, '0')} $suffix';
  }

  @override
  Widget build(BuildContext context) {
    final current = result;
    if (current == null) {
      return const AppCard(child: Center(child: CircularProgressIndicator()));
    }
    if (current.coldStart) {
      return AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('AI availability predictions', style: AppTypography.title),
            const SizedBox(height: 8),
            Text(current.modelMessage, style: AppTypography.body),
            const SizedBox(height: 8),
            const Text('Predictions will become more useful as real availability history is collected.', style: AppTypography.label),
          ],
        ),
      );
    }
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text('AI availability predictions', style: AppTypography.title),
          const SizedBox(height: 10),
          for (final prediction in current.predictions.take(4))
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(child: Text(_time(prediction), style: AppTypography.label)),
                      Text(
                        '${_status(prediction.predictedStatus)} · ${(prediction.confidence * 100).round()}%',
                        style: TextStyle(
                          color: prediction.isConfirmed ? AppColors.deepLavender : AppColors.primaryLavender,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ],
                  ),
                  Text(
                    prediction.isConfirmed ? 'Confirmed' : 'Predicted',
                    style: TextStyle(color: prediction.isConfirmed ? AppColors.deepLavender : AppColors.pink, fontSize: 11),
                  ),
                  for (final reason in prediction.explanation)
                    Text('• $reason', style: AppTypography.body),
                  if (prediction.calendarConflict)
                    const Text('Calendar conflict detected', style: TextStyle(color: AppColors.pink, fontSize: 12)),
                  if (prediction.sleepConflict)
                    const Text('Sleep schedule conflict detected', style: TextStyle(color: AppColors.pink, fontSize: 12)),
                ],
              ),
            ),
        ],
      ),
    );
  }
}
