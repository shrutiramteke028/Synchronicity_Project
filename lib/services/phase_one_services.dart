import '../models/app_models.dart';

class AppSession {
  AppSession._();

  static final AppSession instance = AppSession._();

  String userName = '';
  String userEmail = '';
  String timezone = 'UTC';
  AvailabilityStatus availability = AvailabilityStatus.available;
  int? sleepStartMinutes;
  int? sleepEndMinutes;
  CalendarConnectionStatus? calendarConnection;
  Family? family;
  bool isAdmin = false;
  List<FamilyMember> members = const [];

  void applyBackendMembership({required Family family, required bool admin}) {
    this.family = family;
    isAdmin = admin;
    members = const [];
  }

  void clear() {
    userName = '';
    userEmail = '';
    timezone = 'UTC';
    availability = AvailabilityStatus.available;
    sleepStartMinutes = null;
    sleepEndMinutes = null;
    calendarConnection = null;
    family = null;
    isAdmin = false;
    members = const [];
  }
}

class FamilyService {
  const FamilyService();

  Family? get family => AppSession.instance.family;
  List<FamilyMember> get members => AppSession.instance.members;
}

class TimezoneService {
  Future<String> detect() async => AppSession.instance.timezone;
}
