# Phase 2 Step 10: AI Availability Predictions

## Model choice

The current application did not contain historical availability records and the backend environment did not include scikit-learn. Step 10 therefore uses a lightweight, dependency-free historical-pattern probability model with Laplace smoothing. It is an interpretable probabilistic classifier over:

- Member-local weekday
- Member-local hour
- Historical status observations

The model is intentionally conservative. It trains only on real observations recorded after Step 10 is installed. It does not generate historical data and does not report accuracy until there is enough real data for a chronological holdout evaluation.

The implementation is modular in `backend/app/services/availability_prediction.py`, so a future Logistic Regression, Random Forest, or Gradient Boosting implementation can replace the model without changing the prediction API.

## Historical data

Migration `0006_availability_history` adds the family-scoped `availability_history` table. Real observations are recorded after successful changes to:

- `PATCH /availability/me`
- `PUT /availability/me`
- `PATCH /calendar/emergency`

Only actual state transitions create history rows. Repeating the same manual availability or Emergency Busy value does not create a duplicate. Timezone-only and sleep-schedule-only updates do not create manual availability observations. Emergency Busy ON is recorded as `UNAVAILABLE`; Emergency Busy OFF records the user’s normal availability status.

Existing users receive no fabricated history. New installations begin in cold-start mode.

## Prediction rules and precedence

Predictions never override authoritative information. The precedence is:

1. Emergency Busy → confirmed `UNAVAILABLE`
2. Saved sleep schedule → confirmed `SLEEPING`
3. Confirmed calendar conflict → confirmed `BUSY`
4. Confirmed manual BUSY → confirmed `BUSY`
5. Historical model prediction → non-authoritative prediction
6. Insufficient history → `UNKNOWN` cold-start prediction

The response distinguishes predicted and confirmed results using `is_prediction`, `is_confirmed`, and `prediction_source`.

## API

All endpoints require the existing JWT and family membership:

```text
GET  /predictions/family
GET  /predictions/members/{user_id}
GET  /predictions/evaluation
POST /predictions/retrain
```

Optional query parameters:

```text
time_min=<RFC3339 timestamp>
time_max=<RFC3339 timestamp>
```

Retraining currently evaluates the family’s real historical data and is restricted to family administrators. Because the model is lightweight and rebuilt from persisted observations, no opaque model artifact is required.

## Local setup

```bash
cd backend
python -m venv .venv
# Windows PowerShell
.venv\\Scripts\\Activate.ps1
# macOS/Linux
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Flutter:

```bash
flutter pub get
flutter analyze
flutter test
flutter run
```

## Collecting real history

After users perform availability and Emergency Busy changes, run:

```bash
curl -H "Authorization: Bearer <JWT>" http://localhost:8000/predictions/evaluation
```

The response reports whether the model is trained, the sample count, class count, and chronological holdout metrics. Do not interpret cold-start responses as model performance.

To request retraining as a family administrator:

```bash
curl -X POST -H "Authorization: Bearer <ADMIN_JWT>" http://localhost:8000/predictions/retrain
```

## Flutter dashboard

The dashboard now includes an `AI availability predictions` card above the existing Harmony recommendations card. It displays:

- Predicted or confirmed status
- Confidence percentage
- Explanation based on actual features
- Calendar and sleep conflict indicators
- Cold-start messaging when history is insufficient

Existing Harmony scores, Step 7 Calendar behavior, Step 8 Sleep Schedule behavior, and Step 9 WebSocket updates remain separate and authoritative.

## Limitations

The initial model is intentionally lightweight and not a claim of production ML accuracy. The current history is created from user mutations, so predictions improve only as real usage produces observations. Calendar free/busy details are used as authoritative conflict inputs when supplied by the existing Harmony path; they are not inferred as historical records without an actual calendar response.
