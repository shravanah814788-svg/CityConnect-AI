from __future__ import annotations

import asyncio
from typing import Any, Optional
from google import genai
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.maps_service import google_nearby_places, haversine_km
from backend.models import Ambulance, Bus, BusRoute, BusStop, ChatMessage, CityPlace, GovernmentService


VERIFIED_HELPLINES = [
    {"service": "National Emergency Helpline (All-in-One)", "number": "112"},
    {"service": "Police Emergency", "number": "100"},
    {"service": "Ambulance / Medical Emergency", "number": "108"},
    {"service": "Fire & Rescue", "number": "101"},
    {"service": "Disaster Management Helpline", "number": "1070"},
    {"service": "Women Helpline", "number": "1091"},
]


async def _gather_grounding_context(
    db: Session,
    user_message: str,
    lat: Optional[float],
    lng: Optional[float],
) -> dict[str, Any]:
    routes = db.query(BusRoute).filter(BusRoute.is_active.is_(True)).limit(15).all()
    stops = db.query(BusStop).all()
    live_buses = db.query(Bus).filter(Bus.is_tracking_active.is_(True)).all()
    avail_ambulances = (
        db.query(Ambulance)
        .filter(Ambulance.is_verified.is_(True), Ambulance.availability_status == "available")
        .all()
    )
    places = db.query(CityPlace).filter(CityPlace.is_verified.is_(True)).limit(40).all()
    gov_services = db.query(GovernmentService).filter(GovernmentService.is_verified.is_(True)).all()

    nearest_stops = []
    nearest_hospitals = []
    if lat is not None and lng is not None:
        stop_rows = []
        for s in stops:
            stop_rows.append(
                {
                    "name": s.name,
                    "name_kn": s.name_kn,
                    "route_id": s.route_id,
                    "distance_km": round(haversine_km(lat, lng, s.latitude, s.longitude), 2),
                    "lat": s.latitude,
                    "lng": s.longitude,
                }
            )
        stop_rows.sort(key=lambda x: x["distance_km"])
        nearest_stops = stop_rows[:5]

        hospital_rows = []
        for p in places:
            if p.category.lower() in ("hospitals", "hospital"):
                hospital_rows.append(
                    {
                        "name": p.name,
                        "address": p.address,
                        "phone": p.phone,
                        "distance_km": round(haversine_km(lat, lng, p.latitude, p.longitude), 2),
                        "source": "verified_database",
                    }
                )
        hospital_rows.sort(key=lambda x: x["distance_km"])
        nearest_hospitals = hospital_rows[:5]

        # Enrich with live Google Places if configured and user asks about places/hospitals/stops
        lowered = user_message.lower()
        if any(k in lowered for k in ("hospital", "clinic", "medical", "doctor", "ಆಸ್ಪತ್ರೆ")):
            gp = await google_nearby_places(lat, lng, ["hospital"], radius_m=5000, max_results=5)
            if gp.get("places"):
                nearest_hospitals = gp["places"][:5]

    return {
        "helplines": VERIFIED_HELPLINES,
        "routes": [
            {
                "route_code": r.route_code,
                "name": r.name,
                "name_kn": r.name_kn,
                "origin": r.origin,
                "destination": r.destination,
                "direction": r.direction,
            }
            for r in routes
        ],
        "live_buses": [
            {
                "bus_number": b.bus_number,
                "route_id": b.route_id,
                "operating_status": b.operating_status,
                "availability": b.availability,
                "lat": b.last_lat,
                "lng": b.last_lng,
                "speed_kmh": b.last_speed_kmh,
            }
            for b in live_buses
            if b.last_lat is not None and b.last_lng is not None
        ],
        "verified_available_ambulances_count": len(avail_ambulances),
        "nearest_stops": nearest_stops,
        "nearest_hospitals": nearest_hospitals,
        "verified_city_places_sample": [
            {
                "name": p.name,
                "category": p.category,
                "address": p.address,
                "phone": p.phone,
            }
            for p in places[:15]
        ],
        "government_services": [
            {
                "title": g.title,
                "category": g.category,
                "official_portal_url": g.official_portal_url,
                "required_documents": g.required_documents,
            }
            for g in gov_services
        ],
        "user_gps": {"latitude": lat, "longitude": lng} if lat is not None and lng is not None else None,
    }


def _build_system_instruction(language: str, context: dict[str, Any]) -> str:
    return (
        "You are CityConnect AI ('Your Smart City. Your AI Assistant.'), a helpful, truthful smart city assistant "
        "helping passengers, emergency callers, and visually impaired citizens.\n"
        f"Preferred response language code: {language}. Support English, Kannada (ಕನ್ನಡ), Hindi, and Kannada-English mixed (Kanglish) naturally — "
        "reply in the language the user used or requested.\n\n"
        "STRICT SAFETY & TRUTHFULNESS RULES:\n"
        "1. NEVER invent or fabricate bus departure schedules, live bus GPS positions, ambulance availability, phone numbers, "
        "addresses, or government application statuses.\n"
        "2. Only state live bus tracking or ambulance counts from the VERIFIED LIVE APPLICATION CONTEXT provided below. "
        "If zero live buses are actively transmitting GPS, clearly say no authorized driver GPS feed is currently active.\n"
        "3. Never claim an ambulance has been dispatched unless confirmed in the Emergency Tracking workflow, and always remind users "
        "they can call 112 or 108 directly in an acute emergency.\n"
        "4. For visually impaired users, clearly note that GPS navigation assists with routes and stops but cannot detect potholes, "
        "traffic signals, vehicles, or physical obstacles; always advise safe crossing practices.\n"
        "5. For government services, provide verified official portal URLs from context and state clearly that CityConnect AI does not "
        "submit government applications directly.\n"
        "6. When information is not in the verified context, explicitly state that it could not be verified locally and needs official confirmation.\n\n"
        f"VERIFIED LIVE APPLICATION CONTEXT:\n{context}"
    )


async def generate_chatbot_reply(
    db: Session,
    *,
    session_id: int,
    user_message: str,
    language: str = "en",
    lat: Optional[float] = None,
    lng: Optional[float] = None,
) -> dict[str, Any]:
    settings = get_settings()
    context = await _gather_grounding_context(db, user_message, lat, lng)

    history_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(8)
        .all()
    )
    history_rows.reverse()
    conversation_lines = [
        f"{'User' if m.sender == 'user' else 'Assistant'}: {m.content}"
        for m in history_rows
    ]
    conversation_lines.append(f"User: {user_message}")
    full_prompt = "\n".join(conversation_lines)

    api_key = settings.gemini_api_key.strip()
    if not api_key:
        # Honest fallback: do NOT pretend Gemini responded; inform user of missing key and surface verified DB context.
        summary_lines = [
            "⚠️ **Gemini AI is not configured (`GEMINI_API_KEY` is missing in `.env`).**",
            "CityConnect AI does not generate fake AI responses. Here is verified live data from the CityConnect database:",
            f"- **Active GPS-tracked buses:** {len(context['live_buses'])}",
            f"- **Configured bus routes:** {len(context['routes'])}",
            f"- **Verified available ambulances:** {context['verified_available_ambulances_count']}",
            "- **Verified Emergency Helplines:** Police `100` | Ambulance `108` | Fire `101` | National Emergency `112`",
        ]
        if context["nearest_stops"]:
            top_stops = ", ".join(f"{s['name']} ({s['distance_km']} km)" for s in context["nearest_stops"][:3])
            summary_lines.append(f"- **Nearest bus stops to your GPS:** {top_stops}")
        if context["nearest_hospitals"]:
            top_hosp = ", ".join(f"{h['name']} ({h['distance_km']} km)" for h in context["nearest_hospitals"][:3])
            summary_lines.append(f"- **Nearest hospitals to your GPS:** {top_hosp}")
        summary_lines.append("Add `GEMINI_API_KEY` to `.env` and restart the server to enable full Gemini conversational AI.")
        return {
            "reply": "\n".join(summary_lines),
            "model_used": "unconfigured-verified-lookup",
            "ai_configured": False,
            "grounding_summary": {
                "live_buses": len(context["live_buses"]),
                "available_ambulances": context["verified_available_ambulances_count"],
                "routes": len(context["routes"]),
            },
        }

    system_instruction = _build_system_instruction(language, context)

    def _call_gemini() -> str:
        client = genai.Client(api_key=api_key)
        interaction = client.interactions.create(
            model=settings.gemini_model,
            input=full_prompt,
            system_instruction=system_instruction,
        )
        return interaction.output_text or "I could not generate a response right now. Please try again."

    try:
        reply_text = await asyncio.to_thread(_call_gemini)
        return {
            "reply": reply_text,
            "model_used": settings.gemini_model,
            "ai_configured": True,
            "grounding_summary": {
                "live_buses": len(context["live_buses"]),
                "available_ambulances": context["verified_available_ambulances_count"],
                "routes": len(context["routes"]),
            },
        }
    except Exception as exc:
        return {
            "reply": (
                f"Unable to reach Gemini AI ({exc}). Please verify `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env`. "
                "For immediate emergencies, call 112 or 108."
            ),
            "model_used": f"error:{settings.gemini_model}",
            "ai_configured": True,
            "error": str(exc),
            "grounding_summary": {
                "live_buses": len(context["live_buses"]),
                "available_ambulances": context["verified_available_ambulances_count"],
                "routes": len(context["routes"]),
            },
        }
