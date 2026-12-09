import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:geolocator/geolocator.dart';
import 'package:latlong2/latlong.dart';

import '../models/app_models.dart';
import '../services/family_api_service.dart';
import '../services/phase_one_services.dart';
import '../services/realtime_service.dart';
import '../theme/app_colors.dart';
import '../theme/app_typography.dart';
import '../widgets/app_widgets.dart';

class LiveLocationScreen extends StatefulWidget {
  const LiveLocationScreen({super.key, required this.family});

  final Family family;

  @override
  State<LiveLocationScreen> createState() => _LiveLocationScreenState();
}

class _LiveLocationScreenState extends State<LiveLocationScreen> {
  final _api = FamilyApiService();
  final _realtime = FamilyRealtimeService();
  final _mapController = MapController();
  final Map<int, FamilyLocation> _locations = <int, FamilyLocation>{};
  StreamSubscription<RealtimeLocationEvent>? _locationSubscription;
  StreamSubscription<FamilyRealtimeStatus>? _realtimeStatusSubscription;
  Timer? _pollTimer;
  Timer? _freshnessTimer;
  LocationShareStatus? _myStatus;
  int _staleAfterSeconds = 120;
  bool _loading = true;
  bool _starting = false;
  bool _stopping = false;
  bool _networkAvailable = true;
  bool _permissionDenied = false;
  bool _gpsUnavailable = false;
  String? _error;
  String? _selectedDetails;
  String? _timezoneError;
  LatLng? _lastSent;
  DateTime? _lastSuccessfulUpdate;
  DateTime? _lastTimezoneLookup;
  String? _detectedTimezone;
  DateTime? _detectedLocalTime;

  @override
  void initState() {
    super.initState();
    _locationSubscription = _realtime.locationEvents.listen(_applyRealtimeEvent);
    _realtimeStatusSubscription = _realtime.status.listen(_applyRealtimeStatus);
    _freshnessTimer = Timer.periodic(const Duration(seconds: 5), (_) => _refreshFreshness());
    _load();
    _realtime.connect();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _freshnessTimer?.cancel();
    _locationSubscription?.cancel();
    _realtimeStatusSubscription?.cancel();
    _realtime.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final results = await Future.wait([
        _api.getLocationSharingStatus(),
        _api.getFamilyLocations(),
      ]);
      final status = results[0] as LocationShareStatus;
      final family = results[1] as FamilyLocationsResult;
      if (!mounted) return;
      setState(() {
        _myStatus = status;
        _staleAfterSeconds = family.staleAfterSeconds;
        _lastSuccessfulUpdate = status.lastUpdated;
        _locations
          ..clear()
          ..addEntries(family.locations.map((item) => MapEntry(item.userId, item)));
        _loading = false;
      });
      if (status.isSharing) _beginForegroundUpdates();
    } catch (error) {
      if (mounted) setState(() { _loading = false; _error = _friendlyError(error); });
    }
  }

  void _applyRealtimeStatus(FamilyRealtimeStatus status) {
    if (!mounted) return;
    final connected = status == FamilyRealtimeStatus.connected;
    final disconnected = status == FamilyRealtimeStatus.disconnected || status == FamilyRealtimeStatus.reconnecting;
    if (connected || disconnected) setState(() => _networkAvailable = connected);
    if (connected && _myStatus?.isSharing == true) {
      _refreshLocations();
      _sendCurrentPosition(force: true);
    }
  }

  void _refreshFreshness() {
    if (!mounted || _myStatus?.isSharing != true) return;
    setState(() {});
  }

  String _friendlyError(Object error) {
    final text = error.toString();
    if (text.contains('permission') || text.contains('Permission')) {
      return 'Location permission was denied. Allow browser/device location access and try again.';
    }
    if (text.contains('service') || text.contains('disabled')) {
      return 'Location services are disabled. Enable them and try again.';
    }
    if (text.contains('backend') || text.contains('network') || text.contains('Socket')) {
      return 'No internet connection. Connect to a network to update your location.';
    }
    return 'Live family location is unavailable right now. Please try again.';
  }

  void _applyRealtimeEvent(RealtimeLocationEvent event) {
    if (!mounted) return;
    if (event.type == 'location.sharing_stopped') {
      setState(() => _locations.remove(event.userId));
      return;
    }
    if (event.type == 'location.sharing_started') {
      _refreshLocations();
      return;
    }
    if (event.latitude == null || event.longitude == null || event.lastUpdated == null) return;
    final updated = FamilyLocation(
      userId: event.userId,
      name: event.name,
      latitude: event.latitude,
      longitude: event.longitude,
      lastUpdated: event.lastUpdated!,
      isStale: false,
    );
    setState(() => _locations[event.userId] = updated);
  }

  Future<void> _refreshLocations() async {
    try {
      final result = await _api.getFamilyLocations();
      if (!mounted) return;
      setState(() {
        _staleAfterSeconds = result.staleAfterSeconds;
        _locations
          ..clear()
          ..addEntries(result.locations.map((item) => MapEntry(item.userId, item)));
        _networkAvailable = true;
      });
    } catch (_) {
      if (mounted) setState(() => _networkAvailable = false);
    }
  }

  Future<bool> _preparePermission() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      if (mounted) setState(() => _gpsUnavailable = true);
      return false;
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) permission = await Geolocator.requestPermission();
    if (permission == LocationPermission.denied || permission == LocationPermission.deniedForever) {
      if (mounted) setState(() => _permissionDenied = true);
      return false;
    }
    if (mounted) setState(() { _permissionDenied = false; _gpsUnavailable = false; });
    return true;
  }

  Future<void> _startSharing() async {
    if (_starting || _myStatus?.isSharing == true) return;
    setState(() { _starting = true; _error = null; });
    try {
      if (!await _preparePermission()) return;
      final status = await _api.startLocationSharing();
      if (!mounted) return;
      setState(() {
        _myStatus = status;
        _lastSuccessfulUpdate = null;
      });
      _beginForegroundUpdates();
      await _sendCurrentPosition(force: true);
    } catch (error) {
      if (mounted) setState(() { _networkAvailable = false; _error = _friendlyError(error); });
    } finally {
      if (mounted) setState(() => _starting = false);
    }
  }

  void _beginForegroundUpdates() {
    _pollTimer?.cancel();
    _pollTimer = Timer.periodic(const Duration(seconds: 15), (_) => _sendCurrentPosition());
  }

  Future<void> _sendCurrentPosition({bool force = false}) async {
    if (_myStatus?.isSharing != true) return;
    try {
      final position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(accuracy: LocationAccuracy.high, distanceFilter: 25),
      );
      if (mounted) setState(() { _gpsUnavailable = false; _permissionDenied = false; });
      final point = LatLng(position.latitude, position.longitude);
      if (!force && _lastSent != null && Geolocator.distanceBetween(_lastSent!.latitude, _lastSent!.longitude, point.latitude, point.longitude) < 25) return;
      final status = await _api.updateLocation(latitude: point.latitude, longitude: point.longitude);
      _lastSent = point;
      if (mounted) {
        setState(() {
          _myStatus = status;
          _lastSuccessfulUpdate = status.lastUpdated ?? DateTime.now().toUtc();
          _networkAvailable = true;
          _error = null;
        });
      }
      _lookupTimezone(point);
    } on LocationServiceDisabledException catch (error) {
      if (mounted) setState(() { _gpsUnavailable = true; _error = 'Location services are turned off. Enable them and try again.'; });
    } catch (error) {
      final text = error.toString();
      if (mounted) {
        setState(() {
          _permissionDenied = text.contains('Permission');
          _gpsUnavailable = text.contains('location') || text.contains('Position');
          _networkAvailable = !_gpsUnavailable && !_permissionDenied ? false : _networkAvailable;
          _error = _friendlyError(error);
        });
      }
    }
  }

  Future<void> _lookupTimezone(LatLng point) async {
    final now = DateTime.now();
    if (_lastTimezoneLookup != null && now.difference(_lastTimezoneLookup!).inMinutes < 15) return;
    _lastTimezoneLookup = now;
    try {
      final result = await _api.detectLocationTimezone(latitude: point.latitude, longitude: point.longitude);
      if (!mounted) return;
      setState(() {
        _detectedTimezone = result.timezone;
        _detectedLocalTime = result.localTime;
        _timezoneError = null;
      });
    } catch (_) {
      if (mounted) setState(() => _timezoneError = 'Timezone detection is temporarily unavailable.');
    }
  }

  Future<void> _confirmDetectedTimezone() async {
    final timezone = _detectedTimezone;
    if (timezone == null) return;
    try {
      final result = await _api.updateMyAvailability(currentTimezone: timezone);
      if (!mounted) return;
      setState(() {
        _detectedTimezone = result.currentTimezone;
        _timezoneError = null;
        AppSession.instance.timezone = result.currentTimezone;
      });
    } catch (error) {
      if (mounted) setState(() => _timezoneError = _friendlyError(error));
    }
  }

  Future<void> _stopSharing() async {
    if (_stopping) return;
    setState(() { _stopping = true; _error = null; });
    _pollTimer?.cancel();
    _pollTimer = null;
    try {
      final status = await _api.stopLocationSharing();
      if (mounted) setState(() { _myStatus = status; _lastSent = null; _lastSuccessfulUpdate = null; });
    } catch (error) {
      if (mounted) setState(() { _networkAvailable = false; _error = _friendlyError(error); });
    } finally {
      if (mounted) setState(() => _stopping = false);
    }
  }

  bool get _myLocationFresh {
    final last = _lastSuccessfulUpdate;
    return _myStatus?.isSharing == true && last != null && DateTime.now().toUtc().difference(last.toUtc()).inSeconds <= _staleAfterSeconds;
  }

  String get _sharingState {
    if (_myStatus?.isSharing != true) return 'Sharing stopped';
    if (_permissionDenied) return 'GPS permission denied';
    if (_gpsUnavailable) return 'GPS unavailable';
    if (!_networkAvailable) return 'Network disconnected';
    if (_lastSuccessfulUpdate == null) return 'Waiting for GPS';
    if (!_myLocationFresh) return 'Location stale';
    return 'Sharing – location is updating successfully';
  }

  String _updatedLabel(DateTime value) {
    final age = DateTime.now().toUtc().difference(value.toUtc()).inSeconds;
    if (age < 60) return 'Updated ${age}s ago';
    return 'Updated ${age ~/ 60}m ago';
  }

  String _localTimeLabel(DateTime value) {
    final local = value.toLocal();
    final hour = local.hour % 12 == 0 ? 12 : local.hour % 12;
    final suffix = local.hour >= 12 ? 'PM' : 'AM';
    return '${local.year}-${local.month.toString().padLeft(2, '0')}-${local.day.toString().padLeft(2, '0')} $hour:${local.minute.toString().padLeft(2, '0')} $suffix';
  }

  List<FamilyLocation> get _visibleLocations => _locations.values.where((item) => item.hasCoordinates).toList();

  LatLng get _initialCenter {
    final first = _visibleLocations.isEmpty ? null : _visibleLocations.first;
    if (first != null) return LatLng(first.latitude!, first.longitude!);
    if (_myStatus?.latitude != null && _myStatus?.longitude != null) return LatLng(_myStatus!.latitude!, _myStatus!.longitude!);
    return const LatLng(20, 0);
  }

  @override
  Widget build(BuildContext context) {
    return AppPage(
      title: 'Live Family Location',
      subtitle: widget.family.name,
      child: _loading
          ? const Center(child: CircularProgressIndicator())
          : Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (_error != null) Text(_error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.pink)),
                AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const SectionLabel('My location'),
                      Text(_sharingState, style: AppTypography.label),
                      if (_lastSuccessfulUpdate != null) Text('Last successful update: ${_updatedLabel(_lastSuccessfulUpdate!)}', style: AppTypography.body),
                      const SizedBox(height: 12),
                      _myStatus?.isSharing == true
                          ? PrimaryButton(label: _stopping ? 'Stopping…' : 'Stop sharing', icon: Icons.location_off_outlined, onPressed: _stopping ? null : _stopSharing)
                          : SecondaryButton(label: _starting ? 'Requesting location…' : 'Start sharing', onPressed: _starting ? null : _startSharing),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const SectionLabel('Timezone and local time'),
                      Text('Saved timezone: ${AppSession.instance.timezone}', style: AppTypography.body),
                      if (_detectedTimezone != null) Text('Detected from GPS: $_detectedTimezone', style: AppTypography.body),
                      if (_detectedLocalTime != null) Text('Detected local time: ${_localTimeLabel(_detectedLocalTime!)}', style: AppTypography.body),
                      if (_detectedTimezone != null && _detectedTimezone != AppSession.instance.timezone) ...[
                        const SizedBox(height: 8),
                        SecondaryButton(label: 'Use detected timezone', onPressed: _confirmDetectedTimezone),
                      ],
                      if (_timezoneError != null) Text(_timezoneError!, style: const TextStyle(color: AppColors.pink)),
                    ],
                  ),
                ),
                const SizedBox(height: 14),
                const SectionLabel('Live family location'),
                SizedBox(
                  height: 390,
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(20),
                    child: Stack(
                      children: [
                        FlutterMap(
                          mapController: _mapController,
                          options: MapOptions(initialCenter: _initialCenter, initialZoom: 3),
                          children: [
                            TileLayer(urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', userAgentPackageName: 'com.example.synchronicity'),
                            MarkerLayer(
                              markers: [
                                for (final location in _visibleLocations)
                                  Marker(
                                    point: LatLng(location.latitude!, location.longitude!),
                                    width: 140,
                                    height: 68,
                                    child: GestureDetector(
                                      onTap: () => setState(() => _selectedDetails = '${location.name} · ${_updatedLabel(location.lastUpdated)}'),
                                      child: Column(
                                        children: [
                                          Container(padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4), decoration: BoxDecoration(color: AppColors.white, borderRadius: BorderRadius.circular(12)), child: Text(location.name, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 11, color: AppColors.text))),
                                          const Icon(Icons.location_on, color: AppColors.pink, size: 30),
                                        ],
                                      ),
                                    ),
                                  ),
                              ],
                            ),
                          ],
                        ),
                        const Positioned(right: 8, bottom: 8, child: DecoratedBox(decoration: BoxDecoration(color: AppColors.white), child: Padding(padding: EdgeInsets.all(4), child: Text('© OpenStreetMap contributors', style: TextStyle(fontSize: 10))))),
                      ],
                    ),
                  ),
                ),
                if (_selectedDetails != null) ...[const SizedBox(height: 8), AppCard(child: Text(_selectedDetails!, style: AppTypography.label))],
                const SizedBox(height: 14),
                const SectionLabel('Family members'),
                AppCard(
                  child: _locations.isEmpty
                      ? const Text('No family members are sharing location.', style: AppTypography.body)
                      : Column(children: [for (final location in _locations.values) ListTile(contentPadding: EdgeInsets.zero, leading: Icon(location.hasCoordinates ? Icons.location_on : Icons.location_off, color: location.hasCoordinates ? AppColors.pink : AppColors.secondaryText), title: Text(location.name, style: AppTypography.label), subtitle: Text(location.isStale ? 'Sharing, but location is stale; coordinates are hidden' : _updatedLabel(location.lastUpdated)))]),
                ),
                const SizedBox(height: 8),
                Text('Foreground sharing only. Coordinates are hidden when sharing stops or become stale after $_staleAfterSeconds seconds.', style: const TextStyle(fontSize: 11, color: AppColors.secondaryText)),
              ],
            ),
    );
  }
}
