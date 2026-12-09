import 'package:flutter/material.dart';

abstract final class AppColors {
  static const primaryLavender = Color(0xFF707090);
  static const deepLavender = Color(0xFF666680);
  static const secondaryLavender = Color(0xFF8080A0);
  static const lightLavender = Color(0xFFC0C0D0);
  static const paleMauve = Color(0xFFD0C0D0);
  static const background = Color(0xFFF8F4FC);
  static const white = Color(0xFFFFFFFF);
  static const softGray = Color(0xFFE8E1F0);
  static const pink = Color(0xFFF080A0);
  static const softPink = Color(0xFFF8DDEB);
  static const blushPink = Color(0xFFF2A8C4);
  static const paleBlue = Color(0xFFDDEBF5);
  static const text = Color(0xFF303040);
  static const secondaryText = Color(0xFF707080);
  static const success = Color(0xFF8E83C8);

  // Additional theme colors
  static const deepPlum = Color(0xFF494568);
  static const mutedPlum = Color(0xFF89839D);

// Background gradient
  static const backgroundGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [
      Color(0xFFF8F4FC),
      Color(0xFFF0EAFB),
      Color(0xFFFCEEF5),
    ],
  );

// Festival gradient
  static const festivalGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [
      Color(0xFFE9DFFF),
      Color(0xFFF9DFEC),
      Color(0xFFF3E9FF),
    ],
  );
}
