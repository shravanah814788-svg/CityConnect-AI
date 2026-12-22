from __future__ import annotations

import math
from typing import Any, Optional
import httpx

from backend.config import get_settings


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_eta_minutes(distance_km: float, speed_kmh: Optional[float] = None, default_kmh: float = 24.0) -> int:
    effective_speed = speed_kmh if speed_kmh and speed_kmh >= 5.0 else default_kmh
    minutes = (distance_km / effective_speed) * 60.0
    return max(1, round(minutes))


def _decode_polyline(encoded: str) -> list[list[float]]:
    points: list[list[float]] = []
    index = 0
    lat = 0
    lng = 0
    while index < len(encoded):
        for is_lng in (False, True):
            shift = 0
            result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        points.append([lat / 1e5, lng / 1e5])
    return points


async def google_nearby_places(
    lat: float,
    lng: float,
    included_types: list[str],
    radius_m: float = 5000.0,
    max_results: int = 12,
    language_code: str = "en",
) -> dict[str, Any]:
    settings = get_settings()
    api_key = settings.google_maps_server_api_key.strip()
    if not api_key:
        return {
            "configured": False,
            "source": "unconfigured",
            "places": [],
            "notice": "GOOGLE_MAPS_SERVER_API_KEY is not configured. Showing verified database records only.",
        }

    url = "https://places.googleapis.com/v1/places:searchNearby"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.formattedAddress,places.location,"
            "places.nationalPhoneNumber,places.internationalPhoneNumber,"
            "places.currentOpeningHours,places.googleMapsUri,places.types"
        ),
    }
    body = {
        "includedTypes": included_types,
        "maxResultCount": min(max_results, 20),
        "languageCode": language_code,
        "locationRestriction": {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": float(radius_m),
            }
        },
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, headers=headers, json=body)
        if resp.status_code != 200:
            return {
                "configured": True,
                "source": "google_places_error",
                "places": [],
                "notice": f"Google Places API returned HTTP {resp.status_code}. Verify API key restrictions and billing.",
            }
        data = resp.json()
        results = []
        for p in data.get("places", []):
            loc = p.get("location", {})
            p_lat = loc.get("latitude")
            p_lng = loc.get("longitude")
            if p_lat is None or p_lng is None:
                continue
            dist = round(haversine_km(lat, lng, p_lat, p_lng), 2)
            results.append(
                {
                    "id": p.get("id"),
                    "name": (p.get("displayName") or {}).get("text", "Unnamed place"),
                    "address": p.get("formattedAddress", "Address unavailable"),
                    "phone": p.get("nationalPhoneNumber") or p.get("internationalPhoneNumber"),
                    "latitude": p_lat,
                    "longitude": p_lng,
                    "distance_km": dist,
                    "open_now": (p.get("currentOpeningHours") or {}).get("openNow"),
                    "directions_url": p.get("googleMapsUri")
                    or f"https://www.google.com/maps/dir/?api=1&destination={p_lat},{p_lng}",
                    "types": p.get("types", []),
                    "source": "google_places",
                    "is_verified": True,
                }
            )
        results.sort(key=lambda item: item["distance_km"])
        return {"configured": True, "source": "google_places", "places": results, "notice": None}
    except Exception as exc:
        return {
            "configured": True,
            "source": "google_places_error",
            "places": [],
            "notice": f"Google Places request failed: {exc}",
        }


async def google_compute_route(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    mode: str = "WALK",
    language_code: str = "en",
) -> dict[str, Any]:
    settings = get_settings()
    api_key = settings.google_maps_server_api_key.strip()
    straight_km = round(haversine_km(origin_lat, origin_lng, dest_lat, dest_lng), 2)
    fallback_speed = 4.5 if mode == "WALK" else 28.0
    fallback_eta = estimate_eta_minutes(straight_km, default_kmh=fallback_speed)

    if not api_key:
        return {
            "configured": False,
            "source": "haversine_estimate",
            "mode": mode,
            "distance_meters": int(straight_km * 1000),
            "distance_km": straight_km,
            "duration_seconds": fallback_eta * 60,
            "duration_minutes": fallback_eta,
            "polyline": [[origin_lat, origin_lng], [dest_lat, dest_lng]],
            "steps": [],
            "notice": (
                "GOOGLE_MAPS_SERVER_API_KEY is not configured. Showing straight-line distance/ETA estimate only; "
                "turn-by-turn street instructions require Google Routes API."
            ),
        }

    url = "https://routes.googleapis.com/directions/v2:computeRoutes"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline,"
            "routes.legs.steps.navigationInstruction,routes.legs.steps.distanceMeters,"
            "routes.legs.steps.startLocation,routes.legs.steps.endLocation"
        ),
    }
    body = {
        "origin": {"location": {"latLng": {"latitude": origin_lat, "longitude": origin_lng}}},
        "destination": {"location": {"latLng": {"latitude": dest_lat, "longitude": dest_lng}}},
        "travelMode": mode,
        "languageCode": language_code,
        "units": "METRIC",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, headers=headers, json=body)
        if resp.status_code != 200:
            return {
                "configured": True,
                "source": "haversine_estimate",
                "mode": mode,
                "distance_meters": int(straight_km * 1000),
                "distance_km": straight_km,
                "duration_seconds": fallback_eta * 60,
                "duration_minutes": fallback_eta,
                "polyline": [[origin_lat, origin_lng], [dest_lat, dest_lng]],
                "steps": [],
                "notice": f"Google Routes API returned HTTP {resp.status_code}; showing straight-line fallback estimate.",
            }
        data = resp.json()
        routes = data.get("routes", [])
        if not routes:
            return {
                "configured": True,
                "source": "haversine_estimate",
                "mode": mode,
                "distance_meters": int(straight_km * 1000),
                "distance_km": straight_km,
                "duration_seconds": fallback_eta * 60,
                "duration_minutes": fallback_eta,
                "polyline": [[origin_lat, origin_lng], [dest_lat, dest_lng]],
                "steps": [],
                "notice": "No route returned by Google Routes API.",
            }
        route = routes[0]
        dist_m = int(route.get("distanceMeters", straight_km * 1000))
        dur_str = str(route.get("duration", "0s")).rstrip("s")
        dur_s = int(float(dur_str)) if dur_str else fallback_eta * 60
        encoded = (route.get("polyline") or {}).get("encodedPolyline", "")
        poly_points = _decode_polyline(encoded) if encoded else [[origin_lat, origin_lng], [dest_lat, dest_lng]]
        steps = []
        for leg in route.get("legs", []):
            for idx, st in enumerate(leg.get("steps", []), start=1):
                nav = st.get("navigationInstruction") or {}
                start_ll = ((st.get("startLocation") or {}).get("latLng")) or {}
                end_ll = ((st.get("endLocation") or {}).get("latLng")) or {}
                steps.append(
                    {
                        "step_number": idx,
                        "instruction": nav.get("instructions") or "Continue forward",
                        "maneuver": nav.get("maneuver") or "STRAIGHT",
                        "distance_meters": st.get("distanceMeters", 0),
                        "start_lat": start_ll.get("latitude"),
                        "start_lng": start_ll.get("longitude"),
                        "end_lat": end_ll.get("latitude"),
                        "end_lng": end_ll.get("longitude"),
                    }
                )
        return {
            "configured": True,
            "source": "google_routes",
            "mode": mode,
            "distance_meters": dist_m,
            "distance_km": round(dist_m / 1000.0, 2),
            "duration_seconds": dur_s,
            "duration_minutes": max(1, round(dur_s / 60.0)),
            "polyline": poly_points,
            "steps": steps,
            "notice": None,
        }
    except Exception as exc:
        return {
            "configured": True,
            "source": "haversine_estimate",
            "mode": mode,
            "distance_meters": int(straight_km * 1000),
            "distance_km": straight_km,
            "duration_seconds": fallback_eta * 60,
            "duration_minutes": fallback_eta,
            "polyline": [[origin_lat, origin_lng], [dest_lat, dest_lng]],
            "steps": [],
            "notice": f"Google Routes API request failed ({exc}); showing straight-line fallback estimate.",
        }


async def google_geocode(address: Optional[str] = None, lat: Optional[float] = None, lng: Optional[float] = None) -> dict[str, Any]:
    settings = get_settings()
    api_key = settings.google_maps_server_api_key.strip()
    if not api_key:
        return {
            "configured": False,
            "source": "unconfigured",
            "results": [],
            "notice": "GOOGLE_MAPS_SERVER_API_KEY is not configured.",
        }

    params: dict[str, Any] = {"key": api_key}
    if address:
        params["address"] = address
    elif lat is not None and lng is not None:
        params["latlng"] = f"{lat},{lng}"
    else:
        return {"configured": True, "source": "invalid_query", "results": [], "notice": "Address or coordinates required."}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get("https://maps.googleapis.com/maps/api/geocode/json", params=params)
        data = resp.json()
        if data.get("status") not in ("OK", "ZERO_RESULTS"):
            return {
                "configured": True,
                "source": "google_geocode_error",
                "results": [],
                "notice": f"Google Geocoding status: {data.get('status')}",
            }
        results = []
        for item in data.get("results", [])[:5]:
            loc = (item.get("geometry") or {}).get("location") or {}
            results.append(
                {
                    "formatted_address": item.get("formatted_address"),
                    "latitude": loc.get("lat"),
                    "longitude": loc.get("lng"),
                    "place_id": item.get("place_id"),
                }
            )
        return {"configured": True, "source": "google_geocoding", "results": results, "notice": None}
    except Exception as exc:
        return {"configured": True, "source": "google_geocode_error", "results": [], "notice": str(exc)}
