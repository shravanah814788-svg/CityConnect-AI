from __future__ import annotations

from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.alert_service import evaluate_journey_alerts
from backend.auth import get_current_user, record_audit_log
from backend.database import get_db
from backend.maps_service import haversine_km
from backend.models import (
    Ambulance,
    Bus,
    BusStop,
    Driver,
    EmergencyRequest,
    FavouriteRoute,
    LiveLocationUpdate,
    Notification,
    StopAlertJourney,
    TrackingSession,
    User,
    UserPreference,
)
from backend.schemas import LocationUpdateIn, TrackingStartRequest
from backend.websocket_manager import ws_manager

router = APIRouter(prefix="/api/tracking", tags=["Real-time Opt-In Tracking"])


@router.get("/my-sessions")
def my_tracking_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(TrackingSession)
        .filter(TrackingSession.user_id == user.id)
        .order_by(TrackingSession.started_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": s.id,
            "vehicle_type": s.vehicle_type,
            "vehicle_id": s.vehicle_id,
            "emergency_request_id": s.emergency_request_id,
            "is_active": s.is_active,
            "consent_text": s.consent_text,
            "started_at": s.started_at.isoformat(),
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
        }
        for s in rows
    ]


@router.post("/start", status_code=status.HTTP_201_CREATED)
async def start_tracking_session(
    payload: TrackingStartRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.consent_granted:
        raise HTTPException(status_code=400, detail="Explicit user consent is required before starting GPS tracking.")

    vehicle_id = payload.vehicle_id

    if payload.vehicle_type == "bus":
        drv = db.query(Driver).filter(Driver.user_id == user.id, Driver.driver_type == "bus").first()
        if not drv or not drv.is_verified:
            raise HTTPException(status_code=403, detail="Verified bus driver profile required")
        bus = db.query(Bus).filter(Bus.driver_id == drv.id).first()
        if not bus:
            raise HTTPException(status_code=404, detail="No bus assigned to driver")
        vehicle_id = bus.id
        bus.is_tracking_active = True
        bus.operating_status = "active"
        drv.is_on_duty = True
        drv.current_status = "active"
    elif payload.vehicle_type == "ambulance":
        drv = db.query(Driver).filter(Driver.user_id == user.id, Driver.driver_type == "ambulance").first()
        if not drv or not drv.is_verified:
            raise HTTPException(status_code=403, detail="Verified ambulance driver profile required")
        amb = db.query(Ambulance).filter(Ambulance.driver_id == drv.id).first()
        if not amb:
            raise HTTPException(status_code=404, detail="No ambulance assigned to driver")
        vehicle_id = amb.id
        amb.is_tracking_active = True
        drv.is_on_duty = True
        if drv.current_status == "offline":
            drv.current_status = "available"
    elif payload.vehicle_type == "user_sos":
        if payload.emergency_request_id is not None:
            er = db.get(EmergencyRequest, payload.emergency_request_id)
            if not er or er.requester_user_id != user.id:
                raise HTTPException(status_code=403, detail="Invalid emergency request for SOS tracking")

    # End any previous active sessions for this user + vehicle_type
    prev_sessions = (
        db.query(TrackingSession)
        .filter(
            TrackingSession.user_id == user.id,
            TrackingSession.vehicle_type == payload.vehicle_type,
            TrackingSession.is_active.is_(True),
        )
        .all()
    )
    now = datetime.now(timezone.utc)
    for prev in prev_sessions:
        prev.is_active = False
        prev.ended_at = now

    session = TrackingSession(
        user_id=user.id,
        role=user.role,
        vehicle_type=payload.vehicle_type,
        vehicle_id=vehicle_id,
        emergency_request_id=payload.emergency_request_id,
        is_active=True,
        consent_text=payload.consent_text,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    record_audit_log(
        db,
        actor_user_id=user.id,
        action="tracking_started",
        resource_type="tracking_session",
        resource_id=session.id,
        details={"vehicle_type": payload.vehicle_type, "vehicle_id": vehicle_id},
        request=request,
    )
    return {
        "session_id": session.id,
        "vehicle_type": session.vehicle_type,
        "vehicle_id": session.vehicle_id,
        "is_active": True,
        "consent_text": session.consent_text,
        "started_at": session.started_at.isoformat(),
    }


@router.post("/stop/{session_id}")
async def stop_tracking_session(
    session_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.get(TrackingSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Tracking session not found")
    if session.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to stop this tracking session")

    session.is_active = False
    session.ended_at = datetime.now(timezone.utc)

    if session.vehicle_type == "bus" and session.vehicle_id:
        bus = db.get(Bus, session.vehicle_id)
        if bus:
            bus.is_tracking_active = False
            bus.operating_status = "idle"
            if bus.driver:
                bus.driver.is_on_duty = False
                bus.driver.current_status = "offline"
            await ws_manager.broadcast_rooms(
                ["buses", "admin"],
                {"event": "bus_tracking_stopped", "bus_id": bus.id, "bus_number": bus.bus_number},
            )
    elif session.vehicle_type == "ambulance" and session.vehicle_id:
        amb = db.get(Ambulance, session.vehicle_id)
        if amb:
            amb.is_tracking_active = False
            if amb.driver:
                amb.driver.is_on_duty = False
                amb.driver.current_status = "offline"

    db.commit()
    record_audit_log(
        db,
        actor_user_id=user.id,
        action="tracking_stopped",
        resource_type="tracking_session",
        resource_id=session.id,
        request=request,
    )
    return {"session_id": session.id, "is_active": False}


@router.post("/location")
async def push_live_location(
    payload: LocationUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.get(TrackingSession, payload.session_id)
    if not session or not session.is_active:
        raise HTTPException(status_code=400, detail="Tracking session is not active")
    if session.user_id != user.id:
        raise HTTPException(status_code=403, detail="Cannot push GPS updates for another user's session")

    now = datetime.now(timezone.utc)
    update = LiveLocationUpdate(
        user_id=user.id,
        session_id=session.id,
        vehicle_type=session.vehicle_type,
        vehicle_id=session.vehicle_id,
        emergency_request_id=session.emergency_request_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        accuracy_m=payload.accuracy_m,
        speed_mps=payload.speed_mps,
        heading=payload.heading,
        consent_granted=True,
        recorded_at=now,
    )
    db.add(update)

    speed_kmh = round((payload.speed_mps or 0.0) * 3.6, 1)

    if session.vehicle_type == "bus" and session.vehicle_id:
        bus = db.get(Bus, session.vehicle_id)
        if bus:
            bus.last_lat = payload.latitude
            bus.last_lng = payload.longitude
            bus.last_speed_kmh = speed_kmh
            bus.last_heading = payload.heading
            bus.last_seen_at = now
            bus.is_tracking_active = True
            bus.operating_status = "active"

            # Check favourite stops within 0.8 km for bus approach notifications (debounced 10 min)
            if bus.route_id:
                favs = db.query(FavouriteRoute).filter(FavouriteRoute.route_id == bus.route_id).all()
                recent_cutoff = now - timedelta(minutes=10)
                for fav in favs:
                    if not fav.stop_id:
                        continue
                    pref = db.query(UserPreference).filter(UserPreference.user_id == fav.user_id).first()
                    if pref and not pref.bus_approach_alerts:
                        continue
                    stop = db.get(BusStop, fav.stop_id)
                    if not stop:
                        continue
                    dist_km = haversine_km(payload.latitude, payload.longitude, stop.latitude, stop.longitude)
                    if dist_km <= 0.8:
                        already = (
                            db.query(Notification)
                            .filter(
                                Notification.user_id == fav.user_id,
                                Notification.category == "bus_approach",
                                Notification.related_id == bus.id,
                                Notification.created_at >= recent_cutoff,
                            )
                            .first()
                        )
                        if not already:
                            notif = Notification(
                                user_id=fav.user_id,
                                title=f"Bus {bus.bus_number} Approaching {stop.name}",
                                message=f"Bus {bus.bus_number} is {round(dist_km * 1000)}m from your favourite stop ({stop.name}).",
                                category="bus_approach",
                                related_id=bus.id,
                            )
                            db.add(notif)
                            await ws_manager.broadcast_room(
                                f"user:{fav.user_id}",
                                {
                                    "event": "bus_approaching",
                                    "bus_id": bus.id,
                                    "bus_number": bus.bus_number,
                                    "stop_name": stop.name,
                                    "distance_m": round(dist_km * 1000),
                                },
                            )

            # Evaluate active Bus Passenger StopAlertJourneys watching this bus or route
            watchers = (
                db.query(StopAlertJourney)
                .filter(
                    StopAlertJourney.status == "active",
                    StopAlertJourney.mode == "bus_passenger",
                    (StopAlertJourney.bus_id == bus.id) | (StopAlertJourney.route_id == bus.route_id),
                )
                .all()
            )
            for j in watchers:
                await evaluate_journey_alerts(db, j, bus_override=bus)

            db.commit()
            await ws_manager.broadcast_rooms(
                ["buses", "admin"],
                {
                    "event": "bus_location",
                    "bus_id": bus.id,
                    "bus_number": bus.bus_number,
                    "route_id": bus.route_id,
                    "operating_status": bus.operating_status,
                    "availability": bus.availability,
                    "latitude": payload.latitude,
                    "longitude": payload.longitude,
                    "speed_kmh": speed_kmh,
                    "heading": payload.heading,
                    "recorded_at": now.isoformat(),
                },
            )
            return {"ok": True, "recorded_at": now.isoformat()}

    elif session.vehicle_type == "ambulance" and session.vehicle_id:
        amb = db.get(Ambulance, session.vehicle_id)
        if amb:
            amb.last_lat = payload.latitude
            amb.last_lng = payload.longitude
            amb.last_seen_at = now
            amb.is_tracking_active = True
            # Evaluate active Bus Passenger StopAlertJourneys watching this bus or route
            watchers = (
                db.query(StopAlertJourney)
                .filter(
                    StopAlertJourney.status == "active",
                    StopAlertJourney.mode == "bus_passenger",
                    (StopAlertJourney.bus_id == bus.id) | (StopAlertJourney.route_id == bus.route_id),
                )
                .all()
            )
            for j in watchers:
                await evaluate_journey_alerts(db, j, bus_override=bus)

            db.commit()

            # Strictly scope ambulance live location to admins and active confirmed emergency rooms
            active_reqs = (
                db.query(EmergencyRequest)
                .filter(
                    EmergencyRequest.ambulance_id == amb.id,
                    EmergencyRequest.confirmed_by_driver.is_(True),
                    EmergencyRequest.status.in_(["on_the_way", "arrived"]),
                )
                .all()
            )
            rooms = ["admin"] + [f"emergency:{r.id}" for r in active_reqs] + [f"user:{r.requester_user_id}" for r in active_reqs]
            await ws_manager.broadcast_rooms(
                rooms,
                {
                    "event": "ambulance_location",
                    "ambulance_id": amb.id,
                    "vehicle_number": amb.vehicle_number,
                    "latitude": payload.latitude,
                    "longitude": payload.longitude,
                    "speed_kmh": speed_kmh,
                    "recorded_at": now.isoformat(),
                },
            )
            return {"ok": True, "recorded_at": now.isoformat()}

    elif session.vehicle_type == "user_sos":
        db.commit()
        rooms = ["admin", f"user:{user.id}"]
        if session.emergency_request_id:
            er = db.get(EmergencyRequest, session.emergency_request_id)
            if er:
                rooms.append(f"emergency:{er.id}")
                if er.assigned_driver and er.confirmed_by_driver:
                    rooms.append(f"user:{er.assigned_driver.user_id}")
        await ws_manager.broadcast_rooms(
            rooms,
            {
                "event": "user_sos_location",
                "user_id": user.id,
                "emergency_request_id": session.emergency_request_id,
                "latitude": payload.latitude,
                "longitude": payload.longitude,
                "accuracy_m": payload.accuracy_m,
                "recorded_at": now.isoformat(),
            },
        )
        return {"ok": True, "recorded_at": now.isoformat()}

    db.commit()
    return {"ok": True, "recorded_at": now.isoformat()}
