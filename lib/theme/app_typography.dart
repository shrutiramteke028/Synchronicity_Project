import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

import 'app_colors.dart';

abstract final class AppTypography {
  static const heading = TextStyle(
    fontSize: 25,
    height: 1.16,
    fontWeight: FontWeight.w800,
    letterSpacing: -0.35,
    color: AppColors.text,
  );

  static const title = TextStyle(
    fontSize: 17,
    height: 1.25,
    fontWeight: FontWeight.w700,
    letterSpacing: -0.1,
    color: AppColors.text,
  );

  static const section = TextStyle(
    fontSize: 17,
    height: 1.25,
    fontWeight: FontWeight.w700,
    color: AppColors.text,
  );

  static const body = TextStyle(
    fontSize: 14,
    height: 1.45,
    fontWeight: FontWeight.w400,
    color: AppColors.secondaryText,
  );

  static const label = TextStyle(
    fontSize: 12,
    height: 1.35,
    fontWeight: FontWeight.w600,
    color: AppColors.text,
  );

  static const button = TextStyle(
    fontSize: 15,
    fontWeight: FontWeight.w700,
    color: AppColors.white,
  );
}

ThemeData buildAppTheme() {
  return ThemeData(
    useMaterial3: true,
    scaffoldBackgroundColor: AppColors.background,
    fontFamily: GoogleFonts.nunito().fontFamily,
    colorScheme: ColorScheme.fromSeed(
      seedColor: AppColors.primaryLavender,
      brightness: Brightness.light,
    ).copyWith(
      primary: AppColors.primaryLavender,
      onPrimary: AppColors.white,
      surface: AppColors.white,
      onSurface: AppColors.text,
    ),
    textTheme: const TextTheme(
      headlineMedium: AppTypography.heading,
      titleLarge: AppTypography.title,
      titleMedium: AppTypography.section,
      bodyMedium: AppTypography.body,
      labelLarge: AppTypography.button,
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: AppColors.white,
      contentPadding: const EdgeInsets.symmetric(
        horizontal: 18,
        vertical: 16,
      ),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(18),
        borderSide: const BorderSide(color: AppColors.softGray),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(18),
        borderSide: const BorderSide(color: AppColors.softGray),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(18),
        borderSide: const BorderSide(
          color: AppColors.primaryLavender,
          width: 1.5,
        ),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      labelTextStyle: const WidgetStatePropertyAll(
        TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w600,
          color: AppColors.text,
        ),
      ),
      iconTheme: const WidgetStatePropertyAll(
        IconThemeData(color: AppColors.text),
      ),
    ),
  );
}
