from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from backend.auth import get_current_user, record_audit_log, require_verified_driver
from backend.database import get_db
from backend.maps_service import estimate_eta_minutes, haversine_km
from backend.models import Ambulance, Driver, EmergencyRequest, Notification, TrustedContact, User
from backend.schemas import AmbulanceDriverAction, EmergencyCancelRequest, EmergencyRequestCreate
from backend.websocket_manager import ws_manager

router = APIRouter(prefix="/api/ambulances", tags=["Ambulance & Emergency"])


def _serialize_ambulance(amb: Ambulance, lat: Optional[float] = None, lng: Optional[float] = None) -> dict:
    has_live_gps = bool(amb.is_tracking_active and amb.last_lat is not None and amb.last_lng is not None)
    distance_km = None
    eta_minutes = None
    if has_live_gps and lat is not None and lng is not None:
        distance_km = round(haversine_km(lat, lng, amb.last_lat, amb.last_lng), 2)
        eta_minutes = estimate_eta_minutes(distance_km, default_kmh=36.0)

    return {
        "id": amb.id,
        "vehicle_number": amb.vehicle_number,
        "provider_name": amb.provider_name,
        "vehicle_type": amb.vehicle_type,
        "is_verified": amb.is_verified,
        "availability_status": amb.availability_status,
        "is_tracking_active": amb.is_tracking_active,
        "has_live_gps": has_live_gps,
        "latitude": amb.last_lat if has_live_gps else None,
        "longitude": amb.last_lng if has_live_gps else None,
        "last_seen_at": amb.last_seen_at.isoformat() if amb.last_seen_at else None,
        "distance_km": distance_km,
        "eta_minutes": eta_minutes,
    }


def serialize_emergency_request(req: EmergencyRequest) -> dict:
    amb = req.ambulance
    amb_has_gps = bool(amb and amb.is_tracking_active and amb.last_lat is not None and amb.last_lng is not None)
    eta_minutes = None
    distance_km = None
    if amb_has_gps and req.confirmed_by_driver:
        distance_km = round(haversine_km(req.pickup_lat, req.pickup_lng, amb.last_lat, amb.last_lng), 2)
        eta_minutes = estimate_eta_minutes(distance_km, default_kmh=36.0)

    return {
        "id": req.id,
        "requester_user_id": req.requester_user_id,
        "ambulance_id": req.ambulance_id,
        "assigned_driver_id": req.assigned_driver_id,
        "pickup_lat": req.pickup_lat,
        "pickup_lng": req.pickup_lng,
        "pickup_address": req.pickup_address,
        "location_source": req.location_source,
        "emergency_type": req.emergency_type,
        "notes": req.notes,
        "status": req.status,
        "confirmed_by_driver": req.confirmed_by_driver,
        "dispatch_confirmation_label": (
            "Confirmed by Verified Ambulance Driver"
            if req.confirmed_by_driver
            else "Awaiting Authorized Driver Confirmation — Call 108/112 if Critical"
        ),
        "escalation_note": req.escalation_note,
        "created_at": req.created_at.isoformat(),
        "updated_at": req.updated_at.isoformat(),
        "ambulance": _serialize_ambulance(amb) if amb and req.confirmed_by_driver else (
            {
                "id": amb.id,
                "vehicle_number": amb.vehicle_number,
                "provider_name": amb.provider_name,
                "vehicle_type": amb.vehicle_type,
                "is_verified": amb.is_verified,
                "availability_status": amb.availability_status,
                "has_live_gps": False,
                "latitude": None,
                "longitude": None,
            }
            if amb
            else None
        ),
        "eta_minutes": eta_minutes,
        "distance_km": distance_km,
    }


@router.get("/available")
def list_available_ambulances(
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lng: Optional[float] = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
):
    rows = db.query(Ambulance).filter(Ambulance.is_verified.is_(True)).all()
    items = [_serialize_ambulance(a, lat, lng) for a in rows]
    items.sort(key=lambda x: (x["availability_status"] != "available", not x["has_live_gps"], x["distance_km"] or 9999))
    return items


@router.post("/emergency-requests", status_code=status.HTTP_201_CREATED)
async def create_emergency_request(
    payload: EmergencyRequestCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.consent_share_location:
        raise HTTPException(
            status_code=400,
            detail="Explicit location-sharing consent is required to share emergency coordinates with responders.",
        )

    preferred_amb = None
    if payload.preferred_ambulance_id is not None:
        preferred_amb = db.get(Ambulance, payload.preferred_ambulance_id)
        if not preferred_amb or not preferred_amb.is_verified:
            raise HTTPException(status_code=400, detail="Selected ambulance is not verified")

    # CRITICAL SAFETY RULE: Never pretend an ambulance is dispatched on creation!
    # Status starts as 'pending' and confirmed_by_driver is strictly False.
    req = EmergencyRequest(
        requester_user_id=user.id,
        ambulance_id=preferred_amb.id if preferred_amb else None,
        assigned_driver_id=preferred_amb.driver_id if preferred_amb else None,
        pickup_lat=payload.pickup_lat,
        pickup_lng=payload.pickup_lng,
        pickup_address=payload.pickup_address,
        location_source=payload.location_source,
        emergency_type=payload.emergency_type.strip(),
        notes=payload.notes.strip() if payload.notes else None,
        status="pending",
        confirmed_by_driver=False,
    )
    db.add(req)
    db.flush()

    notified_contacts = []
    if payload.notify_trusted_contacts:
        contacts = (
            db.query(TrustedContact)
            .filter(TrustedContact.user_id == user.id, TrustedContact.notify_on_sos.is_(True))
            .all()
        )
        for c in contacts:
            notified_contacts.append({"name": c.name, "phone": c.phone})

    # Notify admins via persistent notification + WebSocket
    admins = db.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()
    for admin in admins:
        db.add(
            Notification(
                user_id=admin.id,
                title=f"New Emergency Request #{req.id}",
                message=f"{user.full_name} requested {req.emergency_type} assistance. Awaiting verified dispatch.",
                category="emergency",
                related_id=req.id,
            )
        )

    # Notify verified ambulance drivers if available
    drivers = db.query(Driver).filter(Driver.driver_type == "ambulance", Driver.is_verified.is_(True)).all()
    for drv in drivers:
        db.add(
            Notification(
                user_id=drv.user_id,
                title=f"Emergency Alert #{req.id}",
                message=f"Pending {req.emergency_type} request awaiting driver acceptance.",
                category="emergency",
                related_id=req.id,
            )
        )

    db.commit()
    db.refresh(req)

    record_audit_log(
        db,
        actor_user_id=user.id,
        action="emergency_request_created",
        resource_type="emergency_request",
        resource_id=req.id,
        details={"emergency_type": req.emergency_type, "trusted_contacts_count": len(notified_contacts)},
        request=request,
    )

    serialized = serialize_emergency_request(req)
    rooms = ["admin", f"user:{user.id}"] + [f"user:{drv.user_id}" for drv in drivers]
    await ws_manager.broadcast_rooms(
        rooms,
        {"event": "emergency_created", "request": serialized},
    )

    return {
        "request": serialized,
        "trusted_contacts_alert_list": notified_contacts,
        "fallback_emergency_numbers": {"national": "112", "ambulance": "108", "police": "100"},
    }


@router.get("/emergency-requests/my")
def my_emergency_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(EmergencyRequest)
        .filter(EmergencyRequest.requester_user_id == user.id)
        .order_by(EmergencyRequest.created_at.desc())
        .all()
    )
    return [serialize_emergency_request(r) for r in rows]


@router.get("/emergency-requests/{req_id}")
def get_emergency_request(req_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = db.get(EmergencyRequest, req_id)
    if not req:
        raise HTTPException(status_code=404, detail="Emergency request not found")

    is_authorized = user.role == "admin" or req.requester_user_id == user.id
    if user.role == "ambulance_driver":
        drv = db.query(Driver).filter(Driver.user_id == user.id, Driver.is_verified.is_(True)).first()
        if drv and (req.assigned_driver_id == drv.id or req.status in ("pending", "assigned")):
            is_authorized = True

    if not is_authorized:
        raise HTTPException(status_code=403, detail="Not authorized to view this emergency location")

    return serialize_emergency_request(req)


@router.post("/emergency-requests/{req_id}/cancel")
async def cancel_emergency_request(
    req_id: int,
    payload: EmergencyCancelRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = db.get(EmergencyRequest, req_id)
    if not req:
        raise HTTPException(status_code=404, detail="Emergency request not found")
    if req.requester_user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the requester or admin can cancel")
    if req.status in ("completed", "cancelled"):
        raise HTTPException(status_code=400, detail=f"Cannot cancel request in '{req.status}' state")

    req.status = "cancelled"
    req.escalation_note = payload.reason or "Cancelled by user"
    if req.ambulance:
        req.ambulance.availability_status = "available"
    db.commit()
    db.refresh(req)

    serialized = serialize_emergency_request(req)
    await ws_manager.broadcast_rooms(
        ["admin", f"emergency:{req.id}", f"user:{req.requester_user_id}"],
        {"event": "emergency_updated", "request": serialized},
    )
    return serialized


@router.get("/driver/queue")
def ambulance_driver_queue(
    driver: Driver = Depends(require_verified_driver("ambulance")),
    db: Session = Depends(get_db),
):
    amb = db.query(Ambulance).filter(Ambulance.driver_id == driver.id).first()
    reqs = (
        db.query(EmergencyRequest)
        .filter(
            (EmergencyRequest.assigned_driver_id == driver.id)
            | (EmergencyRequest.status == "pending")
        )
        .order_by(EmergencyRequest.created_at.desc())
        .all()
    )
    return {
        "driver_verified": driver.is_verified,
        "ambulance": _serialize_ambulance(amb) if amb else None,
        "requests": [serialize_emergency_request(r) for r in reqs],
    }


@router.post("/driver/requests/{req_id}/action")
async def ambulance_driver_action(
    req_id: int,
    payload: AmbulanceDriverAction,
    request: Request,
    driver: Driver = Depends(require_verified_driver("ambulance")),
    db: Session = Depends(get_db),
):
    amb = db.query(Ambulance).filter(Ambulance.driver_id == driver.id).first()
    if not amb or not amb.is_verified:
        raise HTTPException(status_code=403, detail="Verified ambulance assignment required")

    req = db.get(EmergencyRequest, req_id)
    if not req:
        raise HTTPException(status_code=404, detail="Emergency request not found")

    if payload.action == "accept":
        if req.status not in ("pending", "assigned"):
            raise HTTPException(status_code=400, detail=f"Cannot accept request in '{req.status}' state")
        req.ambulance_id = amb.id
        req.assigned_driver_id = driver.id
        req.confirmed_by_driver = True
        req.status = "on_the_way"
        amb.availability_status = "on_the_way"
        driver.current_status = "on_the_way"
        driver.is_on_duty = True
        notif_msg = f"Verified ambulance {amb.vehicle_number} ({amb.provider_name}) accepted and is on the way."
    elif payload.action == "reject":
        if req.assigned_driver_id == driver.id or req.status in ("pending", "assigned"):
            req.confirmed_by_driver = False
            req.ambulance_id = None
            req.assigned_driver_id = None
            req.status = "pending"
            req.escalation_note = payload.note or "Rejected by driver; returned to dispatch queue"
            amb.availability_status = "available"
            driver.current_status = "available"
            notif_msg = "Driver declined assignment; request returned to urgent dispatch queue."
    elif payload.action in ("on_the_way", "arrived", "completed"):
        if req.assigned_driver_id != driver.id or not req.confirmed_by_driver:
            raise HTTPException(status_code=403, detail="Only the confirming driver can advance this emergency")
        req.status = payload.action
        amb.availability_status = "available" if payload.action == "completed" else payload.action
        driver.current_status = "available" if payload.action == "completed" else payload.action
        notif_msg = f"Ambulance {amb.vehicle_number} status updated to: {payload.action.replace('_', ' ').title()}."
    else:
        raise HTTPException(status_code=400, detail="Unsupported action")

    db.add(
        Notification(
            user_id=req.requester_user_id,
            title=f"Emergency #{req.id} Update",
            message=notif_msg,
            category="emergency",
            related_id=req.id,
        )
    )
    db.commit()
    db.refresh(req)

    record_audit_log(
        db,
        actor_user_id=driver.user_id,
        action=f"ambulance_driver_{payload.action}",
        resource_type="emergency_request",
        resource_id=req.id,
        details={"ambulance_id": amb.id, "status": req.status, "confirmed": req.confirmed_by_driver},
        request=request,
    )

    serialized = serialize_emergency_request(req)
    await ws_manager.broadcast_rooms(
        ["admin", f"emergency:{req.id}", f"user:{req.requester_user_id}"],
        {"event": "emergency_updated", "request": serialized},
    )
    return serialized
