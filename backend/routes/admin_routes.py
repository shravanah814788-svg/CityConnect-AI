from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.auth import record_audit_log, require_roles
from backend.database import get_db
from backend.models import (
    Ambulance,
    AuditLog,
    Bus,
    BusRoute,
    BusStop,
    ChatMessage,
    ChatSession,
    CityPlace,
    CivicReport,
    Driver,
    EmergencyRequest,
    Notification,
    TrackingSession,
    User,
)
from backend.routes.ambulance_routes import serialize_emergency_request
from backend.schemas import (
    AdminDriverVerifyUpdate,
    AdminReportUpdate,
    AdminUserUpdate,
    AmbulanceCreate,
    BusCreate,
    BusRouteCreate,
    BusUpdate,
    CityPlaceCreate,
    EmergencyAssignRequest,
)
from backend.websocket_manager import ws_manager

router = APIRouter(
    prefix="/api/admin",
    tags=["Admin Management"],
    dependencies=[Depends(require_roles("admin"))],
)


@router.get("/stats")
def admin_dashboard_stats(db: Session = Depends(get_db)):
    return {
        "users_total": db.query(User).count(),
        "drivers_total": db.query(Driver).count(),
        "drivers_verified": db.query(Driver).filter(Driver.is_verified.is_(True)).count(),
        "buses_total": db.query(Bus).count(),
        "buses_tracking_live": db.query(Bus).filter(Bus.is_tracking_active.is_(True)).count(),
        "bus_routes_total": db.query(BusRoute).count(),
        "ambulances_total": db.query(Ambulance).count(),
        "ambulances_available": db.query(Ambulance).filter(Ambulance.availability_status == "available", Ambulance.is_verified.is_(True)).count(),
        "emergencies_total": db.query(EmergencyRequest).count(),
        "emergencies_pending": db.query(EmergencyRequest).filter(EmergencyRequest.status == "pending").count(),
        "emergencies_active": db.query(EmergencyRequest).filter(EmergencyRequest.status.in_(["pending", "assigned", "on_the_way", "arrived"])).count(),
        "active_tracking_sessions": db.query(TrackingSession).filter(TrackingSession.is_active.is_(True)).count(),
        "chat_sessions_total": db.query(ChatSession).count(),
        "chat_messages_total": db.query(ChatMessage).count(),
        "civic_reports_total": db.query(CivicReport).count(),
        "city_places_total": db.query(CityPlace).count(),
    }


@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        {
            "id": u.id,
            "full_name": u.full_name,
            "email": u.email,
            "phone": u.phone,
            "role": u.role,
            "is_active": u.is_active,
            "preferred_language": u.preferred_language,
            "created_at": u.created_at.isoformat(),
        }
        for u in users
    ]


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    payload: AdminUserUpdate,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.is_active is not None:
        target.is_active = payload.is_active
    if payload.role is not None:
        target.role = payload.role
    db.commit()
    record_audit_log(
        db,
        actor_user_id=admin.id,
        action="admin_updated_user",
        resource_type="user",
        resource_id=target.id,
        details={"is_active": target.is_active, "role": target.role},
        request=request,
    )
    return {"id": target.id, "is_active": target.is_active, "role": target.role}


@router.get("/drivers")
def list_drivers(db: Session = Depends(get_db)):
    drivers = db.query(Driver).all()
    return [
        {
            "id": d.id,
            "user_id": d.user_id,
            "full_name": d.user.full_name if d.user else None,
            "email": d.user.email if d.user else None,
            "phone": d.user.phone if d.user else None,
            "driver_type": d.driver_type,
            "license_number": d.license_number,
            "badge_id": d.badge_id,
            "is_verified": d.is_verified,
            "is_on_duty": d.is_on_duty,
            "current_status": d.current_status,
            "assigned_bus_id": d.bus.id if d.bus else None,
            "assigned_bus_number": d.bus.bus_number if d.bus else None,
            "assigned_ambulance_id": d.ambulance.id if d.ambulance else None,
            "assigned_ambulance_number": d.ambulance.vehicle_number if d.ambulance else None,
        }
        for d in drivers
    ]


@router.patch("/drivers/{driver_id}/verify")
def verify_driver(
    driver_id: int,
    payload: AdminDriverVerifyUpdate,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    drv = db.get(Driver, driver_id)
    if not drv:
        raise HTTPException(status_code=404, detail="Driver not found")
    drv.is_verified = payload.is_verified
    if payload.is_verified and drv.current_status == "pending_verification":
        drv.current_status = "offline"
    db.commit()
    record_audit_log(
        db,
        actor_user_id=admin.id,
        action="admin_verified_driver",
        resource_type="driver",
        resource_id=drv.id,
        details={"is_verified": drv.is_verified},
        request=request,
    )
    return {"id": drv.id, "is_verified": drv.is_verified}


@router.get("/buses")
def admin_list_buses(db: Session = Depends(get_db)):
    buses = db.query(Bus).all()
    return [
        {
            "id": b.id,
            "bus_number": b.bus_number,
            "registration_number": b.registration_number,
            "route_id": b.route_id,
            "route_code": b.route.route_code if b.route else None,
            "driver_id": b.driver_id,
            "driver_name": b.driver.user.full_name if b.driver and b.driver.user else None,
            "capacity": b.capacity,
            "operating_status": b.operating_status,
            "availability": b.availability,
            "is_tracking_active": b.is_tracking_active,
            "last_lat": b.last_lat,
            "last_lng": b.last_lng,
            "last_seen_at": b.last_seen_at.isoformat() if b.last_seen_at else None,
        }
        for b in buses
    ]


@router.post("/buses", status_code=status.HTTP_201_CREATED)
def admin_create_bus(
    payload: BusCreate,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if db.query(Bus).filter(Bus.bus_number == payload.bus_number.strip()).first():
        raise HTTPException(status_code=400, detail="Bus number already exists")
    if db.query(Bus).filter(Bus.registration_number == payload.registration_number.strip()).first():
        raise HTTPException(status_code=400, detail="Registration number already exists")
    bus = Bus(
        bus_number=payload.bus_number.strip(),
        registration_number=payload.registration_number.strip(),
        route_id=payload.route_id,
        driver_id=payload.driver_id,
        capacity=payload.capacity,
    )
    db.add(bus)
    db.commit()
    db.refresh(bus)
    record_audit_log(db, actor_user_id=admin.id, action="admin_created_bus", resource_type="bus", resource_id=bus.id, request=request)
    return {"id": bus.id, "bus_number": bus.bus_number}


@router.put("/buses/{bus_id}")
def admin_update_bus(
    bus_id: int,
    payload: BusUpdate,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    bus = db.get(Bus, bus_id)
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    for field in ("bus_number", "registration_number", "route_id", "driver_id", "capacity", "operating_status", "availability"):
        val = getattr(payload, field)
        if val is not None:
            setattr(bus, field, val.strip() if isinstance(val, str) else val)
    db.commit()
    return {"id": bus.id, "bus_number": bus.bus_number, "operating_status": bus.operating_status}


@router.delete("/buses/{bus_id}")
def admin_delete_bus(bus_id: int, db: Session = Depends(get_db)):
    bus = db.get(Bus, bus_id)
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    db.delete(bus)
    db.commit()
    return {"deleted": True}


@router.post("/routes", status_code=status.HTTP_201_CREATED)
def admin_create_route(payload: BusRouteCreate, db: Session = Depends(get_db)):
    if db.query(BusRoute).filter(BusRoute.route_code == payload.route_code.strip()).first():
        raise HTTPException(status_code=400, detail="Route code already exists")
    route = BusRoute(
        route_code=payload.route_code.strip(),
        name=payload.name.strip(),
        name_kn=payload.name_kn.strip() if payload.name_kn else None,
        origin=payload.origin.strip(),
        destination=payload.destination.strip(),
        direction=payload.direction.strip(),
        estimated_duration_min=payload.estimated_duration_min,
    )
    db.add(route)
    db.flush()
    for st in payload.stops:
        db.add(
            BusStop(
                route_id=route.id,
                name=st.name.strip(),
                name_kn=st.name_kn.strip() if st.name_kn else None,
                latitude=st.latitude,
                longitude=st.longitude,
                stop_order=st.stop_order,
                landmark=st.landmark,
            )
        )
    db.commit()
    db.refresh(route)
    return {"id": route.id, "route_code": route.route_code}


@router.delete("/routes/{route_id}")
def admin_delete_route(route_id: int, db: Session = Depends(get_db)):
    route = db.get(BusRoute, route_id)
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")
    db.delete(route)
    db.commit()
    return {"deleted": True}


@router.get("/ambulances")
def admin_list_ambulances(db: Session = Depends(get_db)):
    rows = db.query(Ambulance).all()
    return [
        {
            "id": a.id,
            "vehicle_number": a.vehicle_number,
            "provider_name": a.provider_name,
            "vehicle_type": a.vehicle_type,
            "driver_id": a.driver_id,
            "driver_name": a.driver.user.full_name if a.driver and a.driver.user else None,
            "is_verified": a.is_verified,
            "availability_status": a.availability_status,
            "is_tracking_active": a.is_tracking_active,
            "last_lat": a.last_lat,
            "last_lng": a.last_lng,
        }
        for a in rows
    ]


@router.post("/ambulances", status_code=status.HTTP_201_CREATED)
def admin_create_ambulance(payload: AmbulanceCreate, db: Session = Depends(get_db)):
    if db.query(Ambulance).filter(Ambulance.vehicle_number == payload.vehicle_number.strip()).first():
        raise HTTPException(status_code=400, detail="Ambulance vehicle number already exists")
    amb = Ambulance(
        vehicle_number=payload.vehicle_number.strip(),
        provider_name=payload.provider_name.strip(),
        driver_id=payload.driver_id,
        vehicle_type=payload.vehicle_type,
        is_verified=payload.is_verified,
    )
    db.add(amb)
    db.commit()
    db.refresh(amb)
    return {"id": amb.id, "vehicle_number": amb.vehicle_number}


@router.delete("/ambulances/{amb_id}")
def admin_delete_ambulance(amb_id: int, db: Session = Depends(get_db)):
    amb = db.get(Ambulance, amb_id)
    if not amb:
        raise HTTPException(status_code=404, detail="Ambulance not found")
    db.delete(amb)
    db.commit()
    return {"deleted": True}


@router.get("/emergencies")
def admin_list_emergencies(db: Session = Depends(get_db)):
    rows = db.query(EmergencyRequest).order_by(EmergencyRequest.created_at.desc()).all()
    return [serialize_emergency_request(r) for r in rows]


@router.post("/emergencies/{req_id}/assign")
async def admin_assign_ambulance(
    req_id: int,
    payload: EmergencyAssignRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    req = db.get(EmergencyRequest, req_id)
    if not req:
        raise HTTPException(status_code=404, detail="Emergency request not found")
    amb = db.get(Ambulance, payload.ambulance_id)
    if not amb or not amb.is_verified:
        raise HTTPException(status_code=400, detail="Only verified ambulances can be assigned")
    if not amb.driver_id or not amb.driver or not amb.driver.is_verified:
        raise HTTPException(status_code=400, detail="Ambulance must have a verified driver assigned")

    req.ambulance_id = amb.id
    req.assigned_driver_id = amb.driver_id
    req.status = "assigned"
    # CRITICAL: Remains False until the assigned ambulance driver explicitly accepts!
    req.confirmed_by_driver = False
    amb.availability_status = "assigned"

    db.add(
        Notification(
            user_id=amb.driver.user_id,
            title=f"Emergency #{req.id} Assigned",
            message=f"Admin assigned emergency #{req.id} ({req.emergency_type}) to {amb.vehicle_number}. Please accept or reject.",
            category="emergency",
            related_id=req.id,
        )
    )
    db.commit()
    db.refresh(req)

    record_audit_log(
        db,
        actor_user_id=admin.id,
        action="admin_assigned_ambulance",
        resource_type="emergency_request",
        resource_id=req.id,
        details={"ambulance_id": amb.id, "driver_id": amb.driver_id},
        request=request,
    )

    serialized = serialize_emergency_request(req)
    await ws_manager.broadcast_rooms(
        ["admin", f"emergency:{req.id}", f"user:{req.requester_user_id}", f"user:{amb.driver.user_id}"],
        {"event": "emergency_updated", "request": serialized},
    )
    return serialized


@router.get("/tracking-sessions")
def admin_tracking_sessions(db: Session = Depends(get_db)):
    rows = db.query(TrackingSession).order_by(TrackingSession.started_at.desc()).limit(50).all()
    return [
        {
            "id": s.id,
            "user_id": s.user_id,
            "role": s.role,
            "vehicle_type": s.vehicle_type,
            "vehicle_id": s.vehicle_id,
            "is_active": s.is_active,
            "started_at": s.started_at.isoformat(),
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
        }
        for s in rows
    ]


@router.post("/places", status_code=status.HTTP_201_CREATED)
def admin_add_place(payload: CityPlaceCreate, db: Session = Depends(get_db)):
    place = CityPlace(
        name=payload.name.strip(),
        name_kn=payload.name_kn.strip() if payload.name_kn else None,
        category=payload.category.strip(),
        address=payload.address.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        is_verified=payload.is_verified,
        description=payload.description,
        website_url=payload.website_url,
    )
    db.add(place)
    db.commit()
    db.refresh(place)
    return {"id": place.id, "name": place.name}


@router.delete("/places/{place_id}")
def admin_delete_place(place_id: int, db: Session = Depends(get_db)):
    place = db.get(CityPlace, place_id)
    if not place:
        raise HTTPException(status_code=404, detail="City place not found")
    db.delete(place)
    db.commit()
    return {"deleted": True}


@router.get("/reports")
def admin_list_reports(db: Session = Depends(get_db)):
    rows = db.query(CivicReport).order_by(CivicReport.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "category": r.category,
            "description": r.description,
            "location_text": r.location_text,
            "photo_path": r.photo_path,
            "status": r.status,
            "admin_note": r.admin_note,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.patch("/reports/{report_id}")
def admin_update_report(report_id: int, payload: AdminReportUpdate, db: Session = Depends(get_db)):
    report = db.get(CivicReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Civic report not found")
    report.status = payload.status
    if payload.admin_note is not None:
        report.admin_note = payload.admin_note
    db.commit()
    return {"id": report.id, "status": report.status}


@router.get("/audit-logs")
def admin_audit_logs(db: Session = Depends(get_db)):
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(60).all()
    return [
        {
            "id": a.id,
            "actor_user_id": a.actor_user_id,
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "details_json": a.details_json,
            "ip_address": a.ip_address,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]
