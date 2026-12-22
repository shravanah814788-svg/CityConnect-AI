from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.auth import get_current_user, require_verified_driver
from backend.database import get_db
from backend.maps_service import estimate_eta_minutes, haversine_km
from backend.models import Bus, BusRoute, BusStop, Driver, FavouriteRoute, User
from backend.schemas import BusDriverStatusUpdate, FavouriteRouteCreate

router = APIRouter(prefix="/api/buses", tags=["Bus Tracking"])


def _serialize_route(route: BusRoute) -> dict:
    return {
        "id": route.id,
        "route_code": route.route_code,
        "name": route.name,
        "name_kn": route.name_kn,
        "origin": route.origin,
        "destination": route.destination,
        "direction": route.direction,
        "estimated_duration_min": route.estimated_duration_min,
        "is_active": route.is_active,
        "stops": [
            {
                "id": s.id,
                "name": s.name,
                "name_kn": s.name_kn,
                "latitude": s.latitude,
                "longitude": s.longitude,
                "stop_order": s.stop_order,
                "landmark": s.landmark,
            }
            for s in route.stops
        ],
    }


def _serialize_bus(bus: Bus, passenger_lat: Optional[float] = None, passenger_lng: Optional[float] = None) -> dict:
    has_live_gps = bool(bus.is_tracking_active and bus.last_lat is not None and bus.last_lng is not None)
    distance_km = None
    eta_minutes = None
    if has_live_gps and passenger_lat is not None and passenger_lng is not None:
        distance_km = round(haversine_km(passenger_lat, passenger_lng, bus.last_lat, bus.last_lng), 2)
        eta_minutes = estimate_eta_minutes(distance_km, bus.last_speed_kmh, default_kmh=22.0)

    return {
        "id": bus.id,
        "bus_number": bus.bus_number,
        "registration_number": bus.registration_number,
        "capacity": bus.capacity,
        "operating_status": bus.operating_status,
        "availability": bus.availability,
        "is_tracking_active": bus.is_tracking_active,
        "has_live_gps": has_live_gps,
        "latitude": bus.last_lat if has_live_gps else None,
        "longitude": bus.last_lng if has_live_gps else None,
        "speed_kmh": bus.last_speed_kmh if has_live_gps else None,
        "heading": bus.last_heading if has_live_gps else None,
        "last_seen_at": bus.last_seen_at.isoformat() if bus.last_seen_at else None,
        "distance_km": distance_km,
        "eta_minutes": eta_minutes,
        "route": {
            "id": bus.route.id,
            "route_code": bus.route.route_code,
            "name": bus.route.name,
            "name_kn": bus.route.name_kn,
            "origin": bus.route.origin,
            "destination": bus.route.destination,
            "direction": bus.route.direction,
        }
        if bus.route
        else None,
    }


@router.get("/routes")
def list_routes(
    source: Optional[str] = None,
    destination: Optional[str] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
):
    routes = db.query(BusRoute).filter(BusRoute.is_active.is_(True)).all()
    out = []
    for r in routes:
        stop_names = " ".join(s.name.lower() for s in r.stops)
        if q:
            ql = q.strip().lower()
            if ql not in r.route_code.lower() and ql not in r.name.lower() and ql not in stop_names:
                continue
        if source:
            sl = source.strip().lower()
            if sl not in r.origin.lower() and sl not in stop_names:
                continue
        if destination:
            dl = destination.strip().lower()
            if dl not in r.destination.lower() and dl not in stop_names:
                continue
        out.append(_serialize_route(r))
    return out


@router.get("/stops/nearby")
def nearby_bus_stops(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(default=10.0, ge=0.1, le=50.0),
    db: Session = Depends(get_db),
):
    stops = db.query(BusStop).all()
    results = []
    for s in stops:
        dist = round(haversine_km(lat, lng, s.latitude, s.longitude), 2)
        if dist <= radius_km:
            results.append(
                {
                    "id": s.id,
                    "name": s.name,
                    "name_kn": s.name_kn,
                    "latitude": s.latitude,
                    "longitude": s.longitude,
                    "landmark": s.landmark,
                    "route_id": s.route_id,
                    "route_code": s.route.route_code if s.route else None,
                    "route_name": s.route.name if s.route else None,
                    "distance_km": dist,
                    "walk_eta_min": estimate_eta_minutes(dist, default_kmh=4.5),
                    "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={s.latitude},{s.longitude}&travelmode=walking",
                }
            )
    results.sort(key=lambda item: item["distance_km"])
    return results


@router.get("/live")
def list_buses(
    bus_number: Optional[str] = None,
    source: Optional[str] = None,
    destination: Optional[str] = None,
    only_active_gps: bool = False,
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lng: Optional[float] = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
):
    buses = db.query(Bus).all()
    filtered = []
    for b in buses:
        if only_active_gps and not (b.is_tracking_active and b.last_lat is not None and b.last_lng is not None):
            continue
        if bus_number:
            bn = bus_number.strip().lower()
            route_code = b.route.route_code.lower() if b.route else ""
            if bn not in b.bus_number.lower() and bn not in route_code:
                continue
        if source and b.route:
            sl = source.strip().lower()
            stop_names = " ".join(s.name.lower() for s in b.route.stops)
            if sl not in b.route.origin.lower() and sl not in stop_names:
                continue
        elif source and not b.route:
            continue
        if destination and b.route:
            dl = destination.strip().lower()
            stop_names = " ".join(s.name.lower() for s in b.route.stops)
            if dl not in b.route.destination.lower() and dl not in stop_names:
                continue
        elif destination and not b.route:
            continue
        filtered.append(_serialize_bus(b, lat, lng))

    filtered.sort(key=lambda x: (not x["has_live_gps"], x["distance_km"] if x["distance_km"] is not None else 9999))
    return filtered


@router.get("/driver/assigned")
def get_driver_assigned_bus(
    driver: Driver = Depends(require_verified_driver("bus")),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.driver_id == driver.id).first()
    if not bus:
        return {"assigned": False, "bus": None, "driver_verified": driver.is_verified}
    return {
        "assigned": True,
        "driver_verified": driver.is_verified,
        "bus": _serialize_bus(bus),
        "route_detail": _serialize_route(bus.route) if bus.route else None,
    }


@router.patch("/driver/status")
def update_driver_bus_status(
    payload: BusDriverStatusUpdate,
    driver: Driver = Depends(require_verified_driver("bus")),
    db: Session = Depends(get_db),
):
    bus = db.query(Bus).filter(Bus.driver_id == driver.id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="No bus assigned to this driver")
    if payload.operating_status is not None:
        bus.operating_status = payload.operating_status
    if payload.availability is not None:
        bus.availability = payload.availability
    db.commit()
    db.refresh(bus)
    return _serialize_bus(bus)


@router.get("/favourites")
def list_favourite_routes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(FavouriteRoute).filter(FavouriteRoute.user_id == user.id).all()
    return [
        {
            "id": f.id,
            "route_id": f.route_id,
            "stop_id": f.stop_id,
            "route_code": f.route.route_code if f.route else None,
            "route_name": f.route.name if f.route else None,
            "stop_name": f.stop.name if f.stop else None,
        }
        for f in rows
    ]


@router.post("/favourites", status_code=status.HTTP_201_CREATED)
def add_favourite_route(payload: FavouriteRouteCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    route = db.get(BusRoute, payload.route_id)
    if not route:
        raise HTTPException(status_code=404, detail="Bus route not found")
    existing = (
        db.query(FavouriteRoute)
        .filter(FavouriteRoute.user_id == user.id, FavouriteRoute.route_id == payload.route_id)
        .first()
    )
    if existing:
        if payload.stop_id is not None:
            existing.stop_id = payload.stop_id
            db.commit()
        return {"id": existing.id, "route_id": existing.route_id, "stop_id": existing.stop_id}

    fav = FavouriteRoute(user_id=user.id, route_id=payload.route_id, stop_id=payload.stop_id)
    db.add(fav)
    db.commit()
    db.refresh(fav)
    return {"id": fav.id, "route_id": fav.route_id, "stop_id": fav.stop_id}


@router.delete("/favourites/{fav_id}")
def delete_favourite_route(fav_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    fav = db.query(FavouriteRoute).filter(FavouriteRoute.id == fav_id, FavouriteRoute.user_id == user.id).first()
    if not fav:
        raise HTTPException(status_code=404, detail="Favourite route not found")
    db.delete(fav)
    db.commit()
    return {"deleted": True}
