from __future__ import annotations

import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.auth import decode_token
from backend.config import BASE_DIR, get_settings
from backend.database import SessionLocal, init_db
from backend.models import Driver, EmergencyRequest, User
from backend.routes import (
    admin_routes,
    ambulance_routes,
    auth_routes,
    bus_routes,
    chatbot_routes,
    city_routes,
    maps_routes,
    stop_alert_routes,
    tracking_routes,
)
from backend.seed import seed_reference_data
from backend.websocket_manager import ws_manager

settings = get_settings()

# Sliding-window in-memory rate limit buckets
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    with SessionLocal() as db:
        seed_reference_data(db, include_demo_accounts=False)
    yield


app = FastAPI(
    title="CityConnect AI",
    description="Smart Mobility, Emergency & Blind Assistance Platform",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def rate_limit_and_security_headers(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/auth/login") or path.startswith("/api/auth/register") or path.startswith("/api/chat/send"):
        client_ip = request.client.host if request.client else "unknown"
        key = f"{client_ip}:{path}"
        now = time.monotonic()
        bucket = _RATE_BUCKETS[key]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        limit = 30 if path.startswith("/api/chat/send") else 25
        if len(bucket) >= limit:
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Please wait a minute."})
        bucket.append(now)

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


app.include_router(auth_routes.router)
app.include_router(bus_routes.router)
app.include_router(ambulance_routes.router)
app.include_router(tracking_routes.router)
app.include_router(maps_routes.router)
app.include_router(chatbot_routes.router)
app.include_router(city_routes.router)
app.include_router(admin_routes.router)
app.include_router(stop_alert_routes.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "CityConnect AI", "ws_rooms": ws_manager.active_counts()}


@app.websocket("/ws/live")
async def live_websocket(websocket: WebSocket, token: str | None = None):
    if not token:
        await websocket.close(code=4401)
        return
    try:
        payload = decode_token(token)
        user_id = int(payload.get("sub", 0))
    except HTTPException:
        await websocket.close(code=4401)
        return

    with SessionLocal() as db:
        user = db.get(User, user_id)
        if not user or not user.is_active:
            await websocket.close(code=4401)
            return
        rooms = ["buses", f"user:{user.id}"]
        if user.role == "admin":
            rooms.append("admin")

    await ws_manager.connect(websocket, rooms)
    await websocket.send_json({"event": "connected", "rooms": rooms})

    try:
        while True:
            msg = await websocket.receive_json()
            if isinstance(msg, dict) and msg.get("action") == "subscribe_emergency":
                req_id = msg.get("emergency_request_id")
                if isinstance(req_id, int):
                    with SessionLocal() as db:
                        er = db.get(EmergencyRequest, req_id)
                        u = db.get(User, user_id)
                        allowed = False
                        if er and u:
                            if u.role == "admin" or er.requester_user_id == u.id:
                                allowed = True
                            elif u.role == "ambulance_driver":
                                drv = db.query(Driver).filter(Driver.user_id == u.id, Driver.is_verified.is_(True)).first()
                                if drv and er.assigned_driver_id == drv.id:
                                    allowed = True
                        if allowed:
                            await ws_manager.join_room(websocket, f"emergency:{req_id}")
                            await websocket.send_json({"event": "subscribed_emergency", "emergency_request_id": req_id})
                        else:
                            await websocket.send_json({"event": "error", "detail": "Unauthorized emergency room subscription"})
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception:
        await ws_manager.disconnect(websocket)


FRONTEND_DIR = BASE_DIR / "frontend"
UPLOADS_DIR = settings.upload_dir
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")

if (FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")


@app.get("/{page_name:path}", include_in_schema=False)
def serve_frontend_pages(page_name: str):
    if page_name.startswith("api/") or page_name.startswith("ws/"):
        raise HTTPException(status_code=404, detail="Endpoint not found")
    clean = page_name.strip("/") or "index.html"
    if not clean.endswith(".html"):
        candidate = FRONTEND_DIR / f"{clean}.html"
        if candidate.is_file():
            return FileResponse(str(candidate))
    target = (FRONTEND_DIR / clean).resolve()
    if target.is_file() and str(target).startswith(str(FRONTEND_DIR.resolve())):
        return FileResponse(str(target))
    index_file = FRONTEND_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(str(index_file))
    raise HTTPException(status_code=404, detail="Frontend page not found")
