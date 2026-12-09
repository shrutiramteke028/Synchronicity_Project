import 'package:flutter/material.dart';

import '../services/auth_api_service.dart';
import '../services/children_api_service.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class ChildrenDashboardScreen extends StatefulWidget {
  const ChildrenDashboardScreen({super.key, required this.isAdmin});
  final bool isAdmin;

  @override
  State<ChildrenDashboardScreen> createState() => _ChildrenDashboardScreenState();
}

class _ChildrenDashboardScreenState extends State<ChildrenDashboardScreen> {
  final _api = ChildrenApiService();
  List<Map<String, dynamic>> _children = [];
  List<Map<String, dynamic>> _routines = [];
  List<Map<String, dynamic>> _occurrences = [];
  final Map<int, String> _pendingStatuses = {};
  List<Map<String, dynamic>> _incidents = [];
  Map<String, dynamic>? _progress;
  int? _selectedChildId;
  DateTime _selectedDate = DateTime.now();
  bool _loading = true;
  bool _saving = false;
  String? _error;
  List<Map<String, dynamic>> _reportHistory = [];

  Map<String, dynamic>? get _selectedChild {
    for (final child in _children) {
      if (child['id'] == _selectedChildId) return child;
    }
    return null;
  }

  @override
  void initState() {
    super.initState();
    _loadChildren();
  }

  Future<void> _loadChildren() async {
    setState(() { _loading = true; _error = null; });
    try {
      final children = await _api.listChildren();
      final nextId = children.any((child) => child['id'] == _selectedChildId)
          ? _selectedChildId
          : (children.isEmpty ? null : children.first['id'] as int);
      if (mounted) setState(() { _children = children; _selectedChildId = nextId; });
      await _loadChildData();
    } on AuthApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _loadChildData() async {
    final id = _selectedChildId;
    if (id == null) { if (mounted) setState(() { _routines = []; _occurrences = []; _pendingStatuses.clear(); _progress = null; _incidents = []; _reportHistory = []; }); return; }
    try {
      final date = _dateOnly(_selectedDate);
      final results = await Future.wait([
        _api.listRoutines(id),
        _api.daily(id, date),
        _api.weeklyProgress(id, _monday(date)),
        _api.listIncidents(childId: id),
        _api.weeklyReportHistory(childId: id),
      ]);
      if (!mounted) return;
      setState(() {
        _routines = results[0] as List<Map<String, dynamic>>;
        _occurrences = (results[1] as Map<String, dynamic>)['occurrences'] as List<Map<String, dynamic>>? ?? [];
        _pendingStatuses.clear();
        _progress = results[2] as Map<String, dynamic>;
        _incidents = results[3] as List<Map<String, dynamic>>;
        _reportHistory = results[4] as List<Map<String, dynamic>>;
      });
    } on AuthApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    }
  }

  DateTime _dateOnly(DateTime value) => DateTime(value.year, value.month, value.day);
  DateTime _monday(DateTime value) => _dateOnly(value).subtract(Duration(days: value.weekday % 7));
  String _dateText(DateTime value) => '${value.year.toString().padLeft(4, '0')}-${value.month.toString().padLeft(2, '0')}-${value.day.toString().padLeft(2, '0')}';
  String _clock(int minute) => TimeOfDay(hour: minute ~/ 60, minute: minute % 60).format(context);
  String _incidentDateTime(dynamic value) {
    if (value == null) return 'Time unavailable';
    final parsed = DateTime.tryParse(value.toString());
    if (parsed == null) return value.toString();
    final local = parsed.toLocal();
    final time = '${local.hour.toString().padLeft(2, '0')}:${local.minute.toString().padLeft(2, '0')}:${local.second.toString().padLeft(2, '0')}';
    return '${_dateText(local)} $time';
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() { _saving = true; _error = null; });
    try { await action(); await _loadChildData(); }
    on AuthApiException catch (error) { if (mounted) setState(() => _error = error.message); }
    catch (_) { if (mounted) setState(() => _error = 'Something went wrong. Please try again.'); }
    finally { if (mounted) setState(() => _saving = false); }
  }

  Future<void> _showChildForm([Map<String, dynamic>? child]) async {
    final name = TextEditingController(text: child?['name'] as String? ?? '');
    final dob = TextEditingController(text: child?['date_of_birth'] as String? ?? '');
    final photo = TextEditingController(text: child?['photo_url'] as String? ?? '');
    final info = TextEditingController(text: child?['additional_info'] as String? ?? '');
    final formKey = GlobalKey<FormState>();
    final saved = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
      title: Text(child == null ? 'Add child profile' : 'Edit child profile'),
      content: SingleChildScrollView(child: Form(key: formKey, child: Column(mainAxisSize: MainAxisSize.min, children: [
        TextFormField(controller: name, decoration: const InputDecoration(labelText: 'Child’s name'), validator: (v) => v == null || v.trim().isEmpty ? 'Enter a name' : null),
        TextFormField(controller: dob, decoration: const InputDecoration(labelText: 'Date of birth (optional)', hintText: 'YYYY-MM-DD')),
        TextFormField(controller: photo, decoration: const InputDecoration(labelText: 'Photo URL (optional)')),
        TextFormField(controller: info, decoration: const InputDecoration(labelText: 'Additional information (optional)'), maxLines: 2),
      ]))),
      actions: [TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancel')), FilledButton(onPressed: () {
        if (formKey.currentState!.validate()) Navigator.pop(dialogContext, true);
      }, child: const Text('Save'))],
    ));
    if (saved == true) {
      final values = <String, dynamic>{'name': name.text.trim(), 'photo_url': photo.text.trim().isEmpty ? null : photo.text.trim(), 'additional_info': info.text.trim().isEmpty ? null : info.text.trim()};
      if (dob.text.trim().isNotEmpty) values['date_of_birth'] = dob.text.trim();
      await _run(() async {
        if (child == null) {
          final created = await _api.createChild(values);
          _selectedChildId = created['id'] as int;
          _children = await _api.listChildren();
        } else {
          await _api.updateChild(child['id'] as int, values);
          _children = await _api.listChildren();
        }
      });
    }
    name.dispose(); dob.dispose(); photo.dispose(); info.dispose();
  }

  Future<int?> _pickMinute(int initial) async {
    final picked = await showTimePicker(context: context, initialTime: TimeOfDay(hour: initial ~/ 60, minute: initial % 60));
    return picked == null ? null : picked.hour * 60 + picked.minute;
  }

  Future<void> _addRoutine([Map<String, dynamic>? routine]) async {
    final id = _selectedChildId;
    if (id == null) return;
    final activity = TextEditingController(text: routine?['activity_name'] as String? ?? '');
    final description = TextEditingController(text: routine?['description'] as String? ?? '');
    var category = routine?['category'] as String? ?? 'STUDY';
    var start = routine?['start_minute'] as int? ?? 17 * 60;
    var end = routine?['end_minute'] as int? ?? 18 * 60;
    final weekdays = <int>{...(routine?['weekdays'] as List<dynamic>? ?? [0, 1, 2, 3, 4, 5, 6]).cast<int>()};
    final saved = await showDialog<bool>(context: context, builder: (dialogContext) => StatefulBuilder(builder: (context, setDialogState) => AlertDialog(
      title: Text(routine == null ? 'Add recurring activity' : 'Edit recurring activity'),
      content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
        TextField(controller: activity, decoration: const InputDecoration(labelText: 'Activity name')),
        DropdownButtonFormField<String>(value: category, decoration: const InputDecoration(labelText: 'Category'), items: const [
          DropdownMenuItem(value: 'STUDY', child: Text('Study')), DropdownMenuItem(value: 'SCHOOL', child: Text('School')),
          DropdownMenuItem(value: 'EXERCISE', child: Text('Exercise and sports')), DropdownMenuItem(value: 'MEALS', child: Text('Meals')),
          DropdownMenuItem(value: 'PERSONAL_CARE', child: Text('Personal care')), DropdownMenuItem(value: 'READING', child: Text('Reading')),
          DropdownMenuItem(value: 'ENTERTAINMENT', child: Text('Entertainment')), DropdownMenuItem(value: 'SLEEP', child: Text('Sleep')), DropdownMenuItem(value: 'OTHER', child: Text('Other')),
        ], onChanged: (v) => setDialogState(() => category = v ?? 'OTHER')),
        Row(children: [Expanded(child: TextButton(onPressed: () async { final v = await _pickMinute(start); if (v != null) setDialogState(() => start = v); }, child: Text('Starts ${_clock(start)}'))),
          Expanded(child: TextButton(onPressed: () async { final v = await _pickMinute(end); if (v != null) setDialogState(() => end = v); }, child: Text('Ends ${_clock(end)}')))]),
        Wrap(spacing: 3, children: [for (var d = 0; d < 7; d++) FilterChip(label: Text(['M','T','W','T','F','S','S'][d]), selected: weekdays.contains(d), onSelected: (v) => setDialogState(() => v ? weekdays.add(d) : weekdays.remove(d)))]),
        TextField(controller: description, decoration: const InputDecoration(labelText: 'Description (optional)')),
      ])),
      actions: [TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancel')), FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('Save'))],
    )));
    if (saved == true && activity.text.trim().isNotEmpty && weekdays.isNotEmpty && end > start) {
      final values = {'activity_name': activity.text.trim(), 'category': category, 'start_minute': start, 'end_minute': end, 'weekdays': weekdays.toList()..sort(), 'description': description.text.trim().isEmpty ? null : description.text.trim()};
      await _run(() async {
        if (routine == null) {
          await _api.createRoutine(id, values);
        } else {
          await _api.updateRoutine(id, routine['id'] as int, values);
        }
      });
    }
    activity.dispose(); description.dispose();
  }

  Future<void> _changeDay(int shift) async {
    setState(() { _selectedDate = _selectedDate.add(Duration(days: shift)); _pendingStatuses.clear(); });
    await _loadChildData();
  }

  Future<void> _saveStatuses() async {
    final id = _selectedChildId;
    if (id == null) return;
    final values = <Map<String, dynamic>>[];
    for (final occurrence in _occurrences) {
      final value = _pendingStatuses[occurrence['id'] as int] ?? (occurrence['status'] as String? ?? 'NOT_REPORTED');
      if (value != 'NOT_REPORTED') values.add({'occurrence_id': occurrence['id'], 'status': value});
    }
    if (values.isEmpty) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Choose a status before saving.')));
      return;
    }
    var saved = false;
    await _run(() async { await _api.updateStatuses(id, _selectedDate, values); saved = true; });
    if (!saved && mounted) {
      setState(() => _pendingStatuses.clear());
      await _loadChildData();
    }
    if (saved && mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Daily routine saved')));
  }

  Future<void> _editDaySchedule(Map<String, dynamic> item) async {
    final id = _selectedChildId;
    if (id == null) return;
    var start = item['start_minute'] as int;
    var end = item['end_minute'] as int? ?? (start + 30).clamp(1, 1440).toInt();
    final activity = TextEditingController(text: item['activity_name'] as String);
    final saved = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setStateDialog) => AlertDialog(
          title: const Text('Temporary change for this date'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: activity,
                  decoration: const InputDecoration(labelText: 'Activity'),
                ),
                Row(
                  children: [
                    Expanded(
                      child: TextButton(
                        onPressed: () async {
                          final value = await _pickMinute(start);
                          if (value != null) setStateDialog(() => start = value);
                        },
                        child: Text(_clock(start)),
                      ),
                    ),
                    Expanded(
                      child: TextButton(
                        onPressed: () async {
                          final value = await _pickMinute(end);
                          if (value != null) setStateDialog(() => end = value);
                        },
                        child: Text(_clock(end)),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: const Text('Apply today only'),
            ),
          ],
        ),
      ),
    );
    if (saved == true && end > start && activity.text.trim().isNotEmpty) {
      await _run(() async {
        await _api.overrideSchedule(
          id,
          item['id'] as int,
          _selectedDate,
          {
            'activity_name': activity.text.trim(),
            'start_minute': start,
            'end_minute': end,
          },
        );
      });
    }
    activity.dispose();
  }

  Future<void> _reportIncident() async {
    final id = _selectedChildId;
    if (id == null) return;
    var selectedChildId = id;
    final description = TextEditingController();
    var category = 'INJURY';
    final saved = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: const Text('Report child incident'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                DropdownButtonFormField<int>(
                  isExpanded: true,
                  value: selectedChildId,
                  decoration: const InputDecoration(labelText: 'Child'),
                  items: [
                    for (final child in _children)
                      DropdownMenuItem<int>(
                        value: child['id'] as int,
                        child: Text(
                          child['name'] as String,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                  ],
                  onChanged: (value) {
                    if (value != null) {
                      setDialogState(() => selectedChildId = value);
                    }
                  },
                ),
                DropdownButtonFormField<String>(
                  value: category,
                  items: const [
                    DropdownMenuItem(value: 'INJURY', child: Text('Injury')),
                    DropdownMenuItem(value: 'ILLNESS', child: Text('Sudden illness')),
                    DropdownMenuItem(value: 'ACCIDENT', child: Text('Accident')),
                    DropdownMenuItem(
                      value: 'SCHOOL_EMERGENCY',
                      child: Text('School emergency'),
                    ),
                    DropdownMenuItem(value: 'OTHER', child: Text('Other')),
                  ],
                  onChanged: (value) =>
                      setDialogState(() => category = value ?? 'OTHER'),
                ),
                TextField(
                  controller: description,
                  maxLines: 3,
                  decoration: const InputDecoration(
                    labelText: 'Brief description',
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: const Text('Submit report'),
            ),
          ],
        ),
      ),
    );
    if (saved == true) {
      final text = description.text.trim();
      if (text.length < 3) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Add at least three characters to describe the incident.')),
          );
        }
      } else {
        Map<String, dynamic>? savedIncident;
        setState(() {
          _selectedChildId = selectedChildId;
          _saving = true;
          _error = null;
        });
        try {
          savedIncident = await _api.reportIncident(selectedChildId, category, text);
          final incident = savedIncident;
          if (mounted && incident != null) {
            setState(() => _incidents = [incident, ..._incidents]);
          }
          final refreshedIncidents = await _api.listIncidents(childId: selectedChildId);
          if (mounted) {
            setState(() => _incidents = refreshedIncidents);
          }
          if (incident != null && mounted) {
            await showDialog<void>(
              context: context,
              builder: (dialogContext) => AlertDialog(
                title: const Text('Incident report saved'),
                content: SingleChildScrollView(
                  child: Text(
                    '${incident['child_name'] ?? _selectedChild?['name'] ?? 'Child'} · ${_categoryLabel(incident['category'])}\n\n${incident['description'] ?? text}\n\nReported by ${incident['reporter_name'] ?? 'you'}\n${_incidentDateTime(incident['created_at'])}',
                  ),
                ),
                actions: [
                  TextButton(
                    onPressed: () => Navigator.pop(dialogContext),
                    child: const Text('Done'),
                  ),
                ],
              ),
            );
          }
        } on AuthApiException catch (error) {
          if (mounted) {
            setState(() => _error = error.message);
            ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(content: Text(error.message)),
            );
          }
        } catch (_) {
          if (mounted) {
            const message = 'The incident could not be submitted. Please try again.';
            setState(() => _error = message);
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text(message)),
            );
          }
        } finally {
          if (mounted) setState(() => _saving = false);
        }
      }
    }
    description.dispose();
  }

  String _dayName(int day) => const ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][day];

  String _categoryLabel(dynamic category) {
    const labels = {
      'STUDY': 'Study',
      'SCHOOL': 'School',
      'EXERCISE': 'Exercise and sports',
      'MEALS': 'Meals',
      'PERSONAL_CARE': 'Personal care',
      'READING': 'Reading',
      'ENTERTAINMENT': 'Entertainment',
      'SLEEP': 'Sleep',
      'OTHER': 'Other',
      'INJURY': 'Injury',
      'ILLNESS': 'Sudden illness',
      'ACCIDENT': 'Accident',
      'SCHOOL_EMERGENCY': 'School emergency',
    };
    final value = category?.toString() ?? '';
    return labels[value] ?? value.replaceAll('_', ' ').toLowerCase();
  }

  @override
  Widget build(BuildContext context) {
    final child = _selectedChild;
    return AppPage(
      title: 'Children’s Dashboard',
      child: _loading
          ? const Center(child: CircularProgressIndicator())
          : LayoutBuilder(
              builder: (context, _) => Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 960),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (_error != null)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 12),
                          child: Container(
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: AppColors.softPink.withValues(alpha: 0.22),
                              borderRadius: BorderRadius.circular(14),
                            ),
                            child: Text(
                              _error!,
                              style: const TextStyle(color: AppColors.pink),
                            ),
                          ),
                        ),
                      _section(
                        'Children’s Profiles',
                        trailing: IconButton(
                          tooltip: 'Add child',
                          onPressed: _showChildForm,
                          icon: const Icon(Icons.person_add_alt_1,
                              color: AppColors.deepLavender),
                        ),
                        child: _children.isEmpty
                            ? Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  const Text('Add a child profile to get started.',
                                      style: AppTypography.body),
                                  const SizedBox(height: 12),
                                  PrimaryButton(
                                    label: 'Add a child',
                                    icon: Icons.add,
                                    onPressed: _showChildForm,
                                  ),
                                ],
                              )
                            : Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  DropdownButtonFormField<int>(
                                    isExpanded: true,
                                    value: _selectedChildId,
                                    decoration: const InputDecoration(
                                      labelText: 'Choose a child',
                                    ),
                                    items: [
                                      for (final item in _children)
                                        DropdownMenuItem(
                                          value: item['id'] as int,
                                          child: Text(
                                            item['name'] as String,
                                            maxLines: 1,
                                            overflow: TextOverflow.ellipsis,
                                          ),
                                        ),
                                    ],
                                    onChanged: (value) async {
                                      setState(() {
                                        _selectedChildId = value;
                                        _pendingStatuses.clear();
                                      });
                                      await _loadChildData();
                                    },
                                  ),
                                  if (child != null) ...[
                                    const SizedBox(height: 14),
                                    Row(
                                      children: [
                                        CircleAvatar(
                                          backgroundColor: AppColors.lightLavender,
                                          foregroundImage:
                                              (child['photo_url'] as String?)
                                                          ?.isNotEmpty ==
                                                      true
                                                  ? NetworkImage(
                                                      child['photo_url'] as String)
                                                  : null,
                                          child: (child['photo_url'] as String?)
                                                      ?.isNotEmpty ==
                                                  true
                                              ? null
                                              : const Icon(Icons.child_care,
                                                  color: AppColors.deepLavender),
                                        ),
                                        const SizedBox(width: 12),
                                        Expanded(
                                          child: Column(
                                            crossAxisAlignment:
                                                CrossAxisAlignment.start,
                                            children: [
                                              Text(child['name'] as String,
                                                  style: AppTypography.title),
                                              if (child['date_of_birth'] != null)
                                                Text(
                                                  'Born ${child['date_of_birth']}',
                                                  style: AppTypography.label,
                                                ),
                                            ],
                                          ),
                                        ),
                                        IconButton(
                                          tooltip: 'Edit profile',
                                          onPressed: () => _showChildForm(child),
                                          icon: const Icon(Icons.edit_outlined,
                                              color: AppColors.deepLavender),
                                        ),
                                      ],
                                    ),
                                    Align(
                                      alignment: Alignment.centerLeft,
                                      child: TextButton.icon(
                                        onPressed: () async {
                                          final confirmed = await showDialog<bool>(
                                            context: context,
                                            builder: (dialogContext) => AlertDialog(
                                              title: const Text('Delete child profile?'),
                                              content: Text(
                                                'Delete ${child['name']}? Existing routine or incident history is protected and may prevent deletion.',
                                              ),
                                              actions: [
                                                TextButton(
                                                  onPressed: () => Navigator.pop(dialogContext, false),
                                                  child: const Text('Cancel'),
                                                ),
                                                FilledButton(
                                                  style: FilledButton.styleFrom(
                                                    backgroundColor: AppColors.pink,
                                                  ),
                                                  onPressed: () => Navigator.pop(dialogContext, true),
                                                  child: const Text('Delete'),
                                                ),
                                              ],
                                            ),
                                          );
                                          if (confirmed != true || !mounted) return;
                                          try {
                                            await _api.deleteChild(
                                                _selectedChildId!);
                                            await _loadChildren();
                                          } on AuthApiException catch (error) {
                                            if (mounted) {
                                              setState(() => _error = error.message);
                                            }
                                          }
                                        },
                                        icon: const Icon(Icons.delete_outline,
                                            color: AppColors.pink),
                                        label: const Text('Delete profile'),
                                      ),
                                    ),
                                  ],
                                ],
                              ),
                      ),
                      _section(
                        'Weekly Routine Planner',
                        trailing: IconButton(
                          tooltip: 'Add routine',
                          onPressed: child == null ? null : _addRoutine,
                          icon: const Icon(Icons.add_circle_outline,
                              color: AppColors.deepLavender),
                        ),
                        child: child == null
                            ? const Text('Choose a child to view routines.',
                                style: AppTypography.body)
                            : _routines.isEmpty
                                ? const Text('No routines yet. Add one to begin.',
                                    style: AppTypography.body)
                                : Column(
                                    children: [
                                      for (final routine in _routines)
                                        _routineTile(routine),
                                    ],
                                  ),
                      ),
                      _section(
                        'Daily Activity Status',
                        child: child == null
                            ? const Text('Choose a child to update daily status.',
                                style: AppTypography.body)
                            : Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  Wrap(
                                    alignment: WrapAlignment.spaceBetween,
                                    crossAxisAlignment: WrapCrossAlignment.center,
                                    spacing: 8,
                                    runSpacing: 4,
                                    children: [
                                      Text(
                                        '${_dayName(_selectedDate.weekday - 1)} · ${_dateText(_selectedDate)}',
                                        style: AppTypography.title,
                                      ),
                                      Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          IconButton(
                                            tooltip: 'Previous day',
                                            onPressed: () => _changeDay(-1),
                                            icon: const Icon(Icons.chevron_left),
                                          ),
                                          IconButton(
                                            tooltip: 'Choose date',
                                            onPressed: () async {
                                              final picked = await showDatePicker(
                                                context: context,
                                                initialDate: _selectedDate,
                                                firstDate: DateTime(2020),
                                                lastDate: DateTime(2100),
                                              );
                                              if (picked != null) {
                                                setState(() {
                                                  _selectedDate = picked;
                                                  _pendingStatuses.clear();
                                                });
                                                await _loadChildData();
                                              }
                                            },
                                            icon: const Icon(Icons.calendar_month),
                                          ),
                                          IconButton(
                                            tooltip: 'Next day',
                                            onPressed: () => _changeDay(1),
                                            icon: const Icon(Icons.chevron_right),
                                          ),
                                        ],
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 8),
                                  if (_occurrences.isEmpty)
                                    const Text(
                                      'No activities scheduled for this day.',
                                      style: AppTypography.body,
                                    ),
                                  for (var index = 0;
                                      index < _occurrences.length;
                                      index++) ...[
                                    if (index > 0) const Divider(height: 20),
                                    _dailyItem(_occurrences[index]),
                                  ],
                                  if (_occurrences.isNotEmpty) ...[
                                    const SizedBox(height: 12),
                                    PrimaryButton(
                                      label: _saving ? 'Saving…' : 'Save daily update',
                                      icon: Icons.check,
                                      onPressed: _saving ? null : _saveStatuses,
                                    ),
                                  ],
                                ],
                              ),
                      ),
                      _section(
                        'Weekly Progress',
                        child: child == null
                            ? const Text('Choose a child to view weekly progress.',
                                style: AppTypography.body)
                            : _progress == null
                                ? const Text(
                                    'No weekly progress report is available yet.',
                                    style: AppTypography.body)
                                : _progressCard(_progress!),
                      ),
                      _section(
                        'Emergency Reporting',
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            const Text(
                              'For immediate danger, contact local emergency services.',
                              style: AppTypography.body,
                            ),
                            const SizedBox(height: 12),
                            PrimaryButton(
                              label: 'Submit emergency report',
                              icon: Icons.add_alert_outlined,
                              onPressed: child == null || _saving ? null : _reportIncident,
                            ),
                          ],
                        ),
                      ),
                      _section(
                        'Incident History',
                        child: child == null
                            ? const Text('Choose a child to view incident history.',
                                style: AppTypography.body)
                            : _incidents.isEmpty
                                ? const Text('No incidents reported.',
                                    style: AppTypography.body)
                                : Column(
                                    children: [
                                      for (final item in _incidents)
                                        _incidentTile(item),
                                    ],
                                  ),
                      ),
                      const SizedBox(height: 14),
                      SecondaryButton(label: 'Refresh', onPressed: _loadChildren),
                    ],
                  ),
                ),
              ),
            ),
    );
  }

  Widget _section(String title,
      {required Widget child, Widget? trailing}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: AppCard(
        padding: const EdgeInsets.fromLTRB(18, 14, 18, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(child: Text(title, style: AppTypography.title)),
                if (trailing != null) trailing,
              ],
            ),
            const Divider(height: 16),
            child,
          ],
        ),
      ),
    );
  }

  Widget _routineTile(Map<String, dynamic> routine) {
    final days = (routine['weekdays'] as List<dynamic>? ?? const [])
        .map((day) => _dayName(day as int).substring(0, 3))
        .join(', ');
    final endMinute = routine['end_minute'] as int?;
    final active = routine['is_active'] == true;
    final category = routine['category']?.toString() ?? 'OTHER';
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      childrenPadding: const EdgeInsets.only(bottom: 10),
      leading: Container(
        width: 38,
        height: 38,
        decoration: BoxDecoration(
          color: active ? AppColors.lightLavender.withValues(alpha: 0.6) : AppColors.softGray,
          borderRadius: BorderRadius.circular(13),
        ),
        child: Icon(
          active ? _categoryIcon(category) : Icons.pause_circle_outline,
          color: active ? AppColors.deepLavender : AppColors.mutedPlum,
          size: 20,
        ),
      ),
      title: Text(
        routine['activity_name'] as String,
        maxLines: 2,
        overflow: TextOverflow.ellipsis,
        style: AppTypography.title,
      ),
      subtitle: Text(
        '${_clock(routine['start_minute'] as int)}–${endMinute == null ? '—' : _clock(endMinute)} · $days${active ? '' : ' · Paused'}',
        maxLines: 2,
        overflow: TextOverflow.ellipsis,
        style: AppTypography.label,
      ),
      children: [
        Align(
          alignment: Alignment.centerLeft,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(_categoryLabel(routine['category']),
                  style: AppTypography.body),
              if ((routine['description'] as String?)?.isNotEmpty == true)
                Padding(
                  padding: const EdgeInsets.only(top: 4),
                  child: Text(routine['description'] as String,
                      style: AppTypography.label),
                ),
              if (active)
                Wrap(
                  spacing: 8,
                  children: [
                    TextButton.icon(
                      onPressed: () => _addRoutine(routine),
                      icon: const Icon(Icons.edit_outlined),
                      label: const Text('Edit'),
                    ),
                    TextButton.icon(
                      onPressed: () => _run(() => _api.deleteRoutine(
                          _selectedChildId!, routine['id'] as int)),
                      icon: const Icon(Icons.delete_outline,
                          color: AppColors.pink),
                      label: const Text('Delete'),
                    ),
                  ],
                ),
            ],
          ),
        ),
      ],
    );
  }

  IconData _categoryIcon(String category) {
    switch (category) {
      case 'STUDY':
      case 'SCHOOL':
      case 'READING':
        return Icons.menu_book_rounded;
      case 'MEALS':
        return Icons.restaurant_rounded;
      case 'EXERCISE':
        return Icons.sports_soccer_rounded;
      case 'PERSONAL_CARE':
        return Icons.face_retouching_natural_rounded;
      case 'ENTERTAINMENT':
        return Icons.toys_rounded;
      case 'SLEEP':
        return Icons.bedtime_rounded;
      default:
        return Icons.auto_awesome_rounded;
    }
  }

  Widget _incidentTile(Map<String, dynamic> item) {
    final category = _categoryLabel(item['category']);
    final reportedAt = _incidentDateTime(item['created_at']);
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      childrenPadding: const EdgeInsets.only(left: 4, right: 4, bottom: 12),
      leading: const Icon(Icons.health_and_safety_outlined,
          color: AppColors.pink),
      title: Text(
        '${item['child_name'] ?? _selectedChild?['name'] ?? 'Child'} · $category',
        maxLines: 2,
        overflow: TextOverflow.ellipsis,
        style: AppTypography.title,
      ),
      subtitle: Text(reportedAt, style: AppTypography.label),
      children: [
        Align(
          alignment: Alignment.centerLeft,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(item['description']?.toString() ?? '',
                  style: AppTypography.body),
              const SizedBox(height: 4),
              Text(
                'Reported by ${item['reporter_name'] ?? item['reported_by'] ?? '—'}',
                style: AppTypography.label,
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _dailyItem(Map<String, dynamic> item) {
    final status = _pendingStatuses[item['id'] as int] ??
        (item['status'] as String? ?? 'NOT_REPORTED');
    const choices = {
      'COMPLETED': 'Completed',
      'PARTIALLY_COMPLETED': 'Partially completed',
      'NOT_COMPLETED': 'Not completed',
    };
    final statusColor = switch (status) {
      'COMPLETED' => AppColors.deepLavender,
      'PARTIALLY_COMPLETED' => AppColors.primaryLavender,
      'NOT_COMPLETED' => AppColors.pink,
      _ => AppColors.secondaryText,
    };
    final statusLabel = choices[status] ?? 'Not reported';
    final endMinute = item['end_minute'] as int?;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  item['activity_name'] as String,
                  style: AppTypography.title,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              if (item['schedule_overridden'] == true)
                const Padding(
                  padding: EdgeInsets.only(left: 4),
                  child: Text('Today only',
                      style: TextStyle(
                          color: AppColors.deepLavender, fontSize: 11)),
                ),
              IconButton(
                tooltip: 'Change today’s schedule',
                onPressed: () => _editDaySchedule(item),
                icon: const Icon(Icons.edit_calendar_outlined,
                    color: AppColors.deepLavender, size: 20),
              ),
            ],
          ),
          Text(
            '${_categoryLabel(item['category'])} · ${_clock(item['start_minute'] as int)}–${endMinute == null ? '—' : _clock(endMinute)}',
            style: AppTypography.label,
          ),
          if (item['updated_by_name'] != null)
            Padding(
              padding: const EdgeInsets.only(top: 3),
              child: Text(
                'Updated by ${item['updated_by_name']} · ${item['updated_at'] ?? ''}',
                style: AppTypography.label,
              ),
            ),
          const SizedBox(height: 6),
          if (status == 'NOT_REPORTED')
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Text('Current status: $statusLabel',
                  style: AppTypography.label),
            ),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              for (final entry in choices.entries)
                ChoiceChip(
                  label: Text(entry.value),
                  labelStyle: AppTypography.label.copyWith(fontSize: 11),
                  padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
                  showCheckmark: true,
                  selected: status == entry.key,
                  selectedColor: switch (entry.key) {
                    'COMPLETED' => AppColors.lightLavender.withValues(alpha: 0.5),
                    'PARTIALLY_COMPLETED' => AppColors.paleMauve.withValues(alpha: 0.6),
                    _ => AppColors.softPink.withValues(alpha: 0.5),
                  },
                  onSelected: (_) {
                    setState(() => _pendingStatuses[item['id'] as int] = entry.key);
                  },
                ),
            ],
          ),
          if (status != 'NOT_REPORTED')
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Text(
                'Selected: $statusLabel',
                style: TextStyle(color: statusColor, fontSize: 12),
              ),
            ),
        ],
      ),
    );
  }

  Widget _progressCard(Map<String, dynamic> data) {
    final completion = _number(data['completion_percent']);
    final coverage = _number(data['reporting_coverage_percent']);
    final activities = data['activities'] as List<dynamic>? ?? const [];
    final days = data['days'] as List<dynamic>? ?? const [];
    final totalScheduled = _number(data['total_scheduled']) ?? 0;
    final reportHistory = _reportHistory;

    if (totalScheduled == 0) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text('No activities were scheduled for this week.',
              style: AppTypography.body),
          if (reportHistory.isNotEmpty) _reportHistoryExpander(reportHistory),
        ],
      );
    }

    final percent = completion == null
        ? null
        : (completion / 100).clamp(0.0, 1.0).toDouble();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    _percentText(completion),
                    style: AppTypography.heading,
                  ),
                  const Text('Completion', style: AppTypography.label),
                ],
              ),
            ),
            Text(
              coverage == null
                  ? 'Coverage unavailable'
                  : 'Coverage ${coverage.toStringAsFixed(1)}%',
              style: AppTypography.label,
            ),
          ],
        ),
        const SizedBox(height: 10),
        LinearProgressIndicator(
          value: percent,
          minHeight: 7,
          borderRadius: BorderRadius.circular(8),
          color: AppColors.primaryLavender,
          backgroundColor: AppColors.lightLavender.withValues(alpha: 0.35),
        ),
        const SizedBox(height: 10),
        Wrap(
          spacing: 7,
          runSpacing: 2,
          children: [
            _progressChip('Scheduled', _count(data['total_scheduled'])),
            _progressChip('Completed', _count(data['completed'])),
            _progressChip('Partially completed', _count(data['partially_completed'])),
            _progressChip('Not completed', _count(data['not_completed'])),
            _progressChip('Not reported', _count(data['not_reported'])),
          ],
        ),
        if (completion == null)
          const Padding(
            padding: EdgeInsets.only(top: 4),
            child: Text('Not enough updates to calculate completion yet.',
                style: AppTypography.label),
          ),
        if (activities.isNotEmpty || days.isNotEmpty)
          ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: const Text('Activity and day statistics'),
            children: [
              if (activities.isNotEmpty)
                const Align(
                  alignment: Alignment.centerLeft,
                  child: Padding(
                    padding: EdgeInsets.only(bottom: 4),
                    child: Text('By activity', style: AppTypography.title),
                  ),
                ),
              for (final activity in activities)
                _activityProgressTile(activity),
              if (days.isNotEmpty)
                const Align(
                  alignment: Alignment.centerLeft,
                  child: Padding(
                    padding: EdgeInsets.only(top: 8, bottom: 4),
                    child: Text('By day', style: AppTypography.title),
                  ),
                ),
              for (final day in days)
                _dayProgressTile(day),
            ],
          ),
        if (reportHistory.isNotEmpty) _reportHistoryExpander(reportHistory),
      ],
    );
  }

  Widget _progressChip(String label, dynamic value) {
    final color = switch (label) {
      'Completed' => AppColors.lightLavender.withValues(alpha: 0.55),
      'Partially completed' => AppColors.paleMauve.withValues(alpha: 0.55),
      'Not completed' => AppColors.softPink.withValues(alpha: 0.55),
      'Not reported' => AppColors.softGray,
      _ => AppColors.lightLavender.withValues(alpha: 0.3),
    };
    return Chip(
      label: Text('$label: $value'),
      backgroundColor: color,
      visualDensity: VisualDensity.compact,
      materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
    );
  }

  Widget _activityProgressTile(dynamic raw) {
    final activity = raw is Map<String, dynamic> ? raw : <String, dynamic>{};
    return ListTile(
      contentPadding: EdgeInsets.zero,
      dense: true,
      leading: _iconTile(_categoryIcon(activity['category']?.toString() ?? 'OTHER')),
      title: Text(activity['activity_name']?.toString() ?? 'Activity',
          maxLines: 1, overflow: TextOverflow.ellipsis),
      subtitle: Text(
        'Scheduled ${_count(activity['weekly_target'])} · '
        '${_count(activity['completed'])} complete · '
        '${_count(activity['partially_completed'])} partial · '
        '${_count(activity['not_completed'])} not completed · '
        '${_count(activity['not_reported'])} not reported',
      ),
    );
  }

  Widget _dayProgressTile(dynamic raw) {
    final day = raw is Map<String, dynamic> ? raw : <String, dynamic>{};
    final parsed = DateTime.tryParse(day['date']?.toString() ?? '');
    final label = parsed == null ? (day['date']?.toString() ?? 'Day') : _dateText(parsed);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(width: 86, child: Text(label, style: AppTypography.label)),
          Expanded(
            child: Text(
              '${_count(day['completed'])} complete · '
              '${_count(day['partially_completed'])} partial · '
              '${_count(day['not_completed'])} not completed · '
              '${_count(day['not_reported'])} not reported',
              style: AppTypography.label,
            ),
          ),
        ],
      ),
    );
  }

  Widget _iconTile(IconData icon) {
    return Container(
      width: 34,
      height: 34,
      decoration: BoxDecoration(
        color: AppColors.lightLavender.withValues(alpha: 0.5),
        borderRadius: BorderRadius.circular(11),
      ),
      child: Icon(icon, size: 18, color: AppColors.deepLavender),
    );
  }

  num? _number(dynamic value) => value is num ? value : num.tryParse(value?.toString() ?? '');

  String _count(dynamic value) => (_number(value) ?? 0).toStringAsFixed(0);

  String _percentText(num? value) => value == null ? '—' : '${value.toStringAsFixed(1)}%';

  Widget _reportHistoryExpander(List<Map<String, dynamic>> history) {
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: const Text('Weekly report history'),
      children: [
        for (final report in history)
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: Text('${report['week_start']} – ${report['week_end']}'),
            subtitle: Text(
              '${report['total_scheduled']} scheduled · ${report['completed']} completed · ${report['partially_completed']} partial · ${report['not_completed']} not completed · ${report['not_reported']} not reported\nCompletion ${report['completion_percent'] == null ? 'not available' : '${report['completion_percent']}%'} · Coverage ${report['reporting_coverage_percent'] == null ? '—' : '${report['reporting_coverage_percent']}%'}',
            ),
          ),
      ],
    );
  }
}
