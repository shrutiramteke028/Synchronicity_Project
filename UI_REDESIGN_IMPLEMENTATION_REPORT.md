# Synchronicity UI Redesign Implementation Report

## Scope

This update applies the approved lavender/pink Nowa-inspired visual direction to the existing Synchronicity Flutter application. The original FastAPI backend, API services, authentication, models, migrations, and feature workflows were retained.

## Implemented

- Added an authenticated shell with exactly five bottom-navigation destinations:
  - Home
  - Family
  - Calendar
  - Routines
  - Notifications
- Redesigned the existing authenticated dashboard presentation with:
  - Personalized greeting
  - Profile avatar entry point to existing Settings/Profile functionality
  - Backend-backed family member summary
  - Date-driven Indian festival greeting banner
  - Quick-access cards for location, video calls, routines, and calendar
  - Pastel card surfaces and soft lavender/pink design tokens
- Added Family segmented sections for Members, Invitations, and Location while reusing existing family workflows.
- Added Calendar segmented sections for Calendar and Availability using the existing calendar and availability screens/services.
- Integrated the existing ChildrenDashboardScreen as the Routines destination, preserving children, routine planning, daily statuses, progress, emergency reporting, and incident history.
- Added Notifications segmented sections for History and Preferences using the existing notification screens and FCM-backed services.
- Preserved incoming-call detection and acceptance/rejection behavior in the existing dashboard lifecycle.
- Updated the background and accent palette to better match the approved reference screenshots and removed the previous green success accent in favor of lavender.

## Files modified

- `lib/screens/flow_screens.dart`
- `lib/theme/app_colors.dart`

## Files added

- `UI_REDESIGN_IMPLEMENTATION_REPORT.md`

## Existing functionality preserved

No FastAPI endpoints, request/response formats, database models, Alembic migrations, authentication services, notification services, LiveKit services, location-sharing services, or children API services were rewritten or removed.

## Validation

Static validation completed:

- Confirmed the modified Dart file has balanced braces and parentheses.
- Confirmed new color symbols are declared and referenced consistently.
- Confirmed the five navigation destinations are declared exactly once in the shell.
- Confirmed the original backend and migration files remain present in the project copy.
- Confirmed no `.env` file was added to the updated project.

Flutter validation limitation:

- `flutter analyze` and `dart format` could not be executed in this sandbox because Flutter and Dart executables are not installed. They must be run on a machine with the Flutter SDK installed.
- Backend-dependent flows were not claimed as fully tested because no configured backend/database or external Google/Firebase/LiveKit services were available in this sandbox.

## Windows PowerShell run instructions

Run these commands from the extracted project directory.

### 1. Backend environment

```powershell
cd .\backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` with your own local database and service configuration. Do not commit or share the populated `.env` file.

### 2. Start PostgreSQL

Start the PostgreSQL service using the installation method used on your machine. For a Windows service installation, for example:

```powershell
Get-Service *postgres*
Start-Service postgresql-x64-*
```

### 3. Run migrations safely

After setting the database URL in `backend\.env`:

```powershell
cd .\backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
```

This applies existing migrations. It does not reset or drop the database.

### 4. Start FastAPI

```powershell
cd .\backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 5. Install Flutter dependencies and run Chrome

Open a second PowerShell window:

```powershell
cd <path-to>\synchronicity_updated
flutter pub get
dart format lib test
flutter analyze
flutter run -d chrome --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

## Remaining issues / follow-up

- The existing calendar screen currently exposes Google Calendar free/busy and emergency availability controls rather than a full event agenda; this update keeps that original behavior and places it under the new Calendar destination.
- The existing profile/settings screen remains available as a secondary screen opened from the Home avatar, as required.
- A Flutter SDK environment should run formatting, analyzer checks, widget tests, and backend-connected smoke tests before release.
