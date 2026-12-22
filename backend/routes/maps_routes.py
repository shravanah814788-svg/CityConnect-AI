from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.maps_service import (
    google_compute_route,
    google_geocode,
    google_nearby_places,
    haversine_km,
)
from backend.models import BusStop, CityPlace
from backend.schemas import RouteCalcRequest

router = APIRouter(prefix="/api/maps", tags=["Google Maps & Geocoding"])


@router.get("/public-config")
def get_public_maps_config():
    settings = get_settings()
    return {
        "google_maps_browser_key": settings.google_maps_browser_key.strip(),
        "google_maps_browser_configured": bool(settings.google_maps_browser_key.strip()),
        "google_maps_server_configured": bool(settings.google_maps_server_api_key.strip()),
        "gemini_configured": bool(settings.gemini_api_key.strip()),
        "default_city_name": settings.default_city_name,
        "default_center": {
            "lat": settings.default_center_lat,
            "lng": settings.default_center_lng,
        },
    }


@router.get("/nearby")
async def nearby_places(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    category: str = Query(default="hospital"),
    radius_m: int = Query(default=5000, ge=200, le=50000),
    language: str = Query(default="en"),
    db: Session = Depends(get_db),
):
    category_map = {
        "hospital": (["hospital"], ["Hospitals"]),
        "bus_stop": (["bus_station", "transit_station"], ["Bus Stations"]),
        "railway_station": (["train_station"], ["Railway Stations"]),
        "police": (["police"], ["Police Stations"]),
        "fire_station": (["fire_station"], ["Fire Stations"]),
        "all": (["hospital", "bus_station", "police", "train_station"], None),
    }
    google_types, db_cats = category_map.get(category.lower(), (["hospital"], ["Hospitals"]))

    gp = await google_nearby_places(lat, lng, google_types, radius_m=float(radius_m), language_code=language)
    if gp.get("places"):
        return {
            "configured": True,
            "source": "google_places",
            "places": gp["places"],
            "notice": None,
        }

    # Verified DB fallback (never invents places)
    items = []
    if category.lower() in ("bus_stop", "all"):
        for s in db.query(BusStop).all():
            dist = round(haversine_km(lat, lng, s.latitude, s.longitude), 2)
            if dist <= (radius_m / 1000.0) * 3:
                items.append(
                    {
                        "id": f"stop-{s.id}",
                        "name": s.name_kn if language == "kn" and s.name_kn else s.name,
                        "address": s.landmark or (s.route.name if s.route else "City Bus Stop"),
                        "phone": None,
                        "latitude": s.latitude,
                        "longitude": s.longitude,
                        "distance_km": dist,
                        "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={s.latitude},{s.longitude}&travelmode=walking",
                        "source": "verified_database",
                        "is_verified": True,
                    }
                )

    q = db.query(CityPlace).filter(CityPlace.is_verified.is_(True))
    if db_cats:
        q = q.filter(CityPlace.category.in_(db_cats))
    for p in q.all():
        dist = round(haversine_km(lat, lng, p.latitude, p.longitude), 2)
        items.append(
            {
                "id": f"place-{p.id}",
                "name": p.name_kn if language == "kn" and p.name_kn else p.name,
                "address": p.address,
                "phone": p.phone,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "distance_km": dist,
                "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={p.latitude},{p.longitude}",
                "source": "verified_database",
                "is_verified": p.is_verified,
            }
        )

    items.sort(key=lambda x: x["distance_km"])
    return {
        "configured": gp.get("configured", False),
        "source": "verified_database",
        "places": items[:20],
        "notice": gp.get("notice"),
    }


@router.post("/route")
async def compute_navigation_route(payload: RouteCalcRequest):
    return await google_compute_route(
        origin_lat=payload.origin_lat,
        origin_lng=payload.origin_lng,
        dest_lat=payload.dest_lat,
        dest_lng=payload.dest_lng,
        mode=payload.mode,
        language_code=payload.language,
    )


@router.get("/geocode")
async def geocode_query(
    q: Optional[str] = None,
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lng: Optional[float] = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
):
    res = await google_geocode(address=q, lat=lat, lng=lng)
    if res.get("results"):
        return res

    # Verified DB lookup fallback for place names
    if q:
        ql = q.strip().lower()
        matches = []
        for p in db.query(CityPlace).all():
            if ql in p.name.lower() or ql in p.address.lower():
                matches.append(
                    {
                        "formatted_address": f"{p.name}, {p.address}",
                        "latitude": p.latitude,
                        "longitude": p.longitude,
                        "source": "verified_database",
                    }
                )
        for s in db.query(BusStop).all():
            if ql in s.name.lower():
                matches.append(
                    {
                        "formatted_address": f"{s.name} (Bus Stop)",
                        "latitude": s.latitude,
                        "longitude": s.longitude,
                        "source": "verified_database",
                    }
                )
        return {
            "configured": res.get("configured", False),
            "source": "verified_database",
            "results": matches[:8],
            "notice": res.get("notice"),
        }
    return res
