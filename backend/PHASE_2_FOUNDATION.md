# Phase 2 — Steps 1–6 foundation

The FastAPI backend provides the PostgreSQL, SQLAlchemy, Alembic, health,
authentication, family membership, invitation, join-request, admin approval,
member management, timezone, availability, and shared family-member APIs used
by the Flutter application.

Step 4 stores secure invitations and `PENDING` join requests in the existing
`invitations` and `join_requests` tables. Step 5 adds admin-only
approval/rejection and real member management. The existing `APPROVED` enum
value represents the UI's Accept transition.

Step 6 reuses the existing `users.home_timezone` and `users.current_timezone`
columns, adds controlled persisted availability through Alembic migration
`0002_add_user_availability`, and makes `GET /family/members` available to all
members of the authenticated user's family. The endpoint returns real role,
timezone, and availability data for the shared dashboard.

The Step 6 repair adds explicit `users.timezone_setup_completed` state through
incremental migration `0003_tz_setup_completed`. Login routing uses
this persisted state rather than treating `UTC` as incomplete. Existing users
start incomplete and become complete only after a successful timezone update.
No database reset or replacement database is used.
