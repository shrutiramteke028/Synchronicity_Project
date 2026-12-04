import 'package:flutter/material.dart';

class DailyCallController extends ChangeNotifier {
  String status = 'Daily video calling is available in Flutter Web.';
  int participantCount = 0;
  bool joined = false;

  Future<void> join({required String roomUrl, required String meetingToken}) async {
    throw UnsupportedError('Daily Web calling is not available on this platform.');
  }

  Future<void> leave() async {
    joined = false;
    notifyListeners();
  }

  Future<void> setAudioEnabled(bool enabled) async {}
  Future<void> setVideoEnabled(bool enabled) async {}
}

class DailyCallView extends StatelessWidget {
  const DailyCallView({super.key, required this.controller});

  final DailyCallController controller;

  @override
  Widget build(BuildContext context) {
    return const Center(child: Text('Daily video calling is currently supported in Flutter Web.'));
  }
}
