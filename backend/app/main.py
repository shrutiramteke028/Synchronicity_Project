from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.routers import auth, availability, calls, calendar, family, health, harmony, notifications, predictions, realtime


app = FastAPI(title=get_settings().app_name)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r'http://(localhost|127\.0\.0\.1)(:\d+)?',
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(family.router)
app.include_router(availability.router)
app.include_router(calendar.router)
app.include_router(harmony.router)
app.include_router(realtime.router)
app.include_router(predictions.router)
app.include_router(notifications.router)
app.include_router(calls.router)
