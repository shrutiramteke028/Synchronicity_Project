import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../services/auth_api_service.dart';
import '../services/family_api_service.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class NotificationCenterScreen extends StatefulWidget {
  const NotificationCenterScreen({super.key, this.embedded = false});

  final bool embedded;

  @override
  State<NotificationCenterScreen> createState() => _NotificationCenterScreenState();
}

class _NotificationCenterScreenState extends State<NotificationCenterScreen> {
  final _service = FamilyApiService();
  List<NotificationHistoryItem> _items = const [];
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final items = await _service.getNotificationHistory();
      if (mounted) setState(() => _items = items);
    } on AuthApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _markRead(NotificationHistoryItem item) async {
    if (item.isRead) return;
    try {
      await _service.markNotificationRead(item.id);
      await _load();
    } on AuthApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    }
  }

  String _timestamp(DateTime value) {
    final local = value.toLocal();
    String two(int number) => number.toString().padLeft(2, '0');
    return '${local.year}-${two(local.month)}-${two(local.day)} ${two(local.hour)}:${two(local.minute)}';
  }

  @override
  Widget build(BuildContext context) {
    final content = _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? AppCard(
                  color: AppColors.softPink.withValues(alpha: 0.45),
                  child: Column(
                  children: [
                    const Icon(Icons.notifications_off_outlined, color: AppColors.pink, size: 30),
                    const SizedBox(height: 8),
                    Text(_error!, style: AppTypography.body, textAlign: TextAlign.center),
                    const SizedBox(height: 12),
                    PrimaryButton(label: 'Try again', onPressed: _load),
                  ],
                  ),
                )
              : _items.isEmpty
                  ? const AppCard(
                      child: Column(
                        children: [
                          SoftIllustration(icon: Icons.notifications_none_rounded),
                          SizedBox(height: 8),
                          Text('You’re all caught up', style: AppTypography.title),
                          SizedBox(height: 4),
                          Text('New family updates will appear here.', style: AppTypography.body, textAlign: TextAlign.center),
                        ],
                      ),
                    )
                  : Column(
                      children: [
                        for (final item in _items)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 12),
                            child: AppCard(
                              padding: const EdgeInsets.fromLTRB(14, 14, 12, 14),
                              child: InkWell(
                                onTap: () => _markRead(item),
                                child: Row(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Container(
                                      width: 40,
                                      height: 40,
                                      decoration: BoxDecoration(
                                        color: item.isRead ? AppColors.lightLavender.withValues(alpha: 0.55) : AppColors.softPink,
                                        borderRadius: BorderRadius.circular(14),
                                      ),
                                      child: Icon(
                                        item.isRead ? Icons.notifications_none_rounded : Icons.notifications_active_rounded,
                                        color: item.isRead ? AppColors.primaryLavender : AppColors.pink,
                                        size: 21,
                                      ),
                                    ),
                                    const SizedBox(width: 12),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Text(item.title, style: AppTypography.title, maxLines: 2, overflow: TextOverflow.ellipsis),
                                          const SizedBox(height: 4),
                                          Text(item.body, style: AppTypography.body, maxLines: 3, overflow: TextOverflow.ellipsis),
                                          const SizedBox(height: 6),
                                          Text(_timestamp(item.createdAt), style: AppTypography.label.copyWith(color: AppColors.mutedPlum)),
                                        ],
                                      ),
                                    ),
                                    if (!item.isRead)
                                      const Padding(
                                        padding: EdgeInsets.only(left: 8),
                                        child: Icon(Icons.circle, size: 8, color: AppColors.pink),
                                      ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                      ],
                    );
    if (widget.embedded) {
      return SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        child: content,
      );
    }
    return AppPage(
      title: 'Notifications',
      subtitle: 'Your family updates and scheduling activity.',
      child: content,
    );
  }
}
