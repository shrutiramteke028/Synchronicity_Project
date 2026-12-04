import 'package:flutter/material.dart';

import '../models/app_models.dart';
import '../services/auth_api_service.dart';
import '../services/family_api_service.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class NotificationCenterScreen extends StatefulWidget {
  const NotificationCenterScreen({super.key});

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
    return AppPage(
      title: 'Notifications',
      subtitle: 'Your family updates and scheduling activity.',
      child: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Column(
                  children: [
                    Text(_error!, style: const TextStyle(color: AppColors.pink)),
                    const SizedBox(height: 12),
                    PrimaryButton(label: 'Try again', onPressed: _load),
                  ],
                )
              : _items.isEmpty
                  ? const AppCard(child: Text('No notifications yet.', style: AppTypography.body))
                  : Column(
                      children: [
                        for (final item in _items)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 10),
                            child: AppCard(
                              child: InkWell(
                                onTap: () => _markRead(item),
                                child: Row(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Icon(
                                      item.isRead ? Icons.notifications_none : Icons.notifications_active,
                                      color: item.isRead ? AppColors.secondaryText : AppColors.deepLavender,
                                    ),
                                    const SizedBox(width: 12),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Text(item.title, style: AppTypography.title),
                                          const SizedBox(height: 4),
                                          Text(item.body, style: AppTypography.body),
                                          const SizedBox(height: 6),
                                          Text(_timestamp(item.createdAt), style: AppTypography.label),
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
                    ),
    );
  }
}
