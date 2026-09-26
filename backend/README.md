# Synchronicity backend foundation

This directory contains the Phase 2 Step 1 FastAPI foundation for the existing Flutter application.

## Local setup

```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
# Create a local .env with your PostgreSQL URL and JWT settings.
# Use synchronicity_dev as the database name; never commit this file.
export PYTHONPATH=.
alembic upgrade head
uvicorn app.main:app --reload
```

Health endpoints:

- `GET /health`
- `GET /health/db`
- `POST /auth/register`
- `POST /auth/login`
- `GET /family/me`
- `POST /family`

Family endpoints require the bearer token returned by registration or login.
The authenticated user can retrieve their current membership and create one
family. The creator is automatically added to `family_members` as `ADMIN`.

For local configuration, use placeholders like:

```text
DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/synchronicity_dev
JWT_SECRET=YOUR_JWT_SECRET
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
```
