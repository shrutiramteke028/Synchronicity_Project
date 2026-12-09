import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.routers import auth, availability, calls, calendar, children, family, health, harmony, location_sharing, notifications, predictions, realtime


app = FastAPI(title=get_settings().app_name)
_scheduler_stop = threading.Event()
_scheduler_thread: threading.Thread | None = None


@app.on_event('startup')
def start_child_routine_scheduler() -> None:
    global _scheduler_thread
    if _scheduler_thread is None or not _scheduler_thread.is_alive():
        _scheduler_stop.clear()
        from app.services.child_routine_scheduler import scheduler_loop
        _scheduler_thread = threading.Thread(target=scheduler_loop, args=(_scheduler_stop,), daemon=True, name='child-routine-scheduler')
        _scheduler_thread.start()


@app.on_event('shutdown')
def stop_child_routine_scheduler() -> None:
    _scheduler_stop.set()
    if _scheduler_thread and _scheduler_thread.is_alive():
        _scheduler_thread.join(timeout=5)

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
app.include_router(location_sharing.router)
app.include_router(children.router)
