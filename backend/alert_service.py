from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.maps_service import estimate_eta_minutes, haversine_km
from backend.models import (
    AlertDeliveryLog,
    Bus,
    DevicePushToken,
    Notification,
    StopAlertJourney,
    TrustedContact,
)
from backend.websocket_manager import ws_manager


def _single_lang_phrase(stage: str, distance_m: int, is_kn: bool, dest_name: str, bus_number: Optional[str] = None) -> tuple[str, str, str]:
    if stage == "passenger_arrived":
        if is_kn:
            return (
                "ಗಮ್ಯಸ್ಥಾನ ತಲುಪಿದ್ದೀರಿ",
                f"ನೀವು {dest_name} ತಲುಪಿದ್ದೀರಿ.",
                "ನೀವು ನಿಮ್ಮ ಗಮ್ಯಸ್ಥಾನ ತಲುಪಿದ್ದೀರಿ.",
            )
        return (
            "Destination Arrived",
            f"You have arrived at {dest_name}.",
            "Your destination has arrived.",
        )

    if stage == "bus_arrived_at_stop":
        b_label = bus_number or "Bus"
        if is_kn:
            return (
                f"{b_label} ನಿಲ್ದಾಣ ತಲುಪಿದೆ",
                f"{b_label} ನಿಮ್ಮ ಆಯ್ಕೆಯ ನಿಲ್ದಾಣವನ್ನು ತಲುಪಿದೆ. ದಯವಿಟ್ಟು ಇಳಿಯಲು ಸಿದ್ಧರಾಗಿ.",
                "ದಯವಿಟ್ಟು ಇಳಿಯಲು ಸಿದ್ಧರಾಗಿ.",
            )
        return (
            f"{b_label} Reached Selected Stop",
            f"{b_label} has reached {dest_name}. Please get ready to exit.",
            "Your bus stop is approaching. Please get ready to exit.",
        )

    if stage == "bus_approaching_stop":
        b_label = bus_number or "Bus"
        if is_kn:
            return (
                f"{b_label} ಹತ್ತಿರ ಬರುತ್ತಿದೆ",
                f"{b_label} {dest_name} ನಿಲ್ದಾಣದಿಂದ ಸುಮಾರು {distance_m} ಮೀಟರ್ ದೂರದಲ್ಲಿದೆ.",
                "ನಿಮ್ಮ ಬಸ್ ನಿಲ್ದಾಣ ಹತ್ತಿರ ಬರುತ್ತಿದೆ.",
            )
        return (
            f"{b_label} Approaching {dest_name}",
            f"{b_label} is ~{distance_m} meters from {dest_name}.",
            "Your bus stop is approaching.",
        )

    if stage == "signal_lost":
        if is_kn:
            return (
                "GPS ಸಿಗ್ನಲ್ ಕಡಿತಗೊಂಡಿದೆ",
                "GPS ಸಿಗ್ನಲ್ ಲಭ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ತೆರೆದ ಸ್ಥಳದಲ್ಲಿ ನಿಂತು ಪರಿಶೀಲಿಸಿ.",
                "GPS ಸಿಗ್ನಲ್ ಕಡಿತಗೊಂಡಿದೆ. ದಯವಿಟ್ಟು ಎಚ್ಚರಿಕೆಯಿಂದಿರಿ.",
            )
        return (
            "GPS Tracking Interrupted",
            "GPS signal was lost or degraded. Stop alert accuracy may be affected.",
            "GPS tracking is interrupted. Please check your location signal.",
        )

    # Threshold stage (e.g., 500m, 100m)
    if is_kn:
        if distance_m <= 150:
            spoken = "ನಿಮ್ಮ ಬಸ್ ನಿಲ್ದಾಣ ಹತ್ತಿರ ಬರುತ್ತಿದೆ. ದಯವಿಟ್ಟು ಇಳಿಯಲು ಸಿದ್ಧರಾಗಿ."
        else:
            spoken = f"ನಿಮ್ಮ ಗಮ್ಯಸ್ಥಾನ {distance_m} ಮೀಟರ್ ದೂರದಲ್ಲಿದೆ. ನಿಮ್ಮ ಬಸ್ ನಿಲ್ದಾಣ ಹತ್ತಿರ ಬರುತ್ತಿದೆ."
        return (
            f"{dest_name} — {distance_m} ಮೀಟರ್",
            f"ನಿಮ್ಮ ಗಮ್ಯಸ್ಥಾನ {dest_name} {distance_m} ಮೀಟರ್ ದೂರದಲ್ಲಿದೆ.",
            spoken,
        )

    if distance_m == 500:
        spoken = "Your destination is 500 meters away. Please get ready to exit."
    elif distance_m <= 150:
        spoken = "Your bus stop is approaching. Please get ready to exit."
    else:
        spoken = f"Your destination is {distance_m} meters away."
    return (
        f"Approaching {dest_name} ({distance_m} m)",
        f"You are {distance_m} meters from {dest_name}.",
        spoken,
    )


def _voice_phrase(
    stage: str,
    distance_m: int,
    language: str,
    dest_name_en: str,
    dest_name_kn: Optional[str] = None,
    bus_number: Optional[str] = None,
) -> tuple[str, str, str, list[dict[str, str]]]:
    """Return (title, message, spoken_text, spoken_parts) supporting en, kn, and bilingual kn+en."""
    kn_name = dest_name_kn or dest_name_en
    if language == "kn+en":
        kn_title, kn_msg, kn_spoken = _single_lang_phrase(stage, distance_m, True, kn_name, bus_number=bus_number)
        en_title, en_msg, en_spoken = _single_lang_phrase(stage, distance_m, False, dest_name_en, bus_number=bus_number)
        return (
            f"{kn_title} | {en_title}",
            f"{kn_msg}\n{en_msg}",
            f"{kn_spoken} | {en_spoken}",
            [
                {"lang": "kn-IN", "text": kn_spoken},
                {"lang": "en-IN", "text": en_spoken},
            ],
        )

    is_kn = language == "kn"
    title, msg, spoken = _single_lang_phrase(stage, distance_m, is_kn, kn_name if is_kn else dest_name_en, bus_number=bus_number)
    return (
        title,
        msg,
        spoken,
        [{"lang": "kn-IN" if is_kn else "en-IN", "text": spoken}],
    )


async def dispatch_android_push(
    db: Session,
    *,
    user_id: int,
    journey_id: Optional[int],
    stage: str,
    title: str,
    body: str,
    data: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    settings = get_settings()
    tokens = (
        db.query(DevicePushToken)
        .filter(DevicePushToken.user_id == user_id, DevicePushToken.is_active.is_(True), DevicePushToken.platform == "android")
        .all()
    )
    results = []
    if not tokens:
        return results

    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if settings.expo_push_access_token.strip():
        headers["Authorization"] = f"Bearer {settings.expo_push_access_token.strip()}"

    for tok in tokens:
        payload = {
            "to": tok.push_token,
            "title": title,
            "body": body,
            "sound": "default",
            "priority": "high",
            "channelId": "stop-alerts",
            "data": data or {},
        }
        status_str = "failed"
        msg_id = None
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post("https://exp.host/--/api/v2/push/send", headers=headers, json=payload)
            if resp.status_code == 200:
                resp_json = resp.json()
                item = resp_json.get("data", {})
                if isinstance(item, dict) and item.get("status") == "ok":
                    status_str = "delivered_to_provider"
                    msg_id = item.get("id")
        except Exception:
            status_str = "failed"

        db.add(
            AlertDeliveryLog(
                journey_id=journey_id,
                user_id=user_id,
                channel="push_android",
                stage=stage,
                recipient=tok.push_token[:32],
                message_body=body,
                provider_status=status_str,
                provider_message_id=msg_id,
            )
        )
        results.append({"token_id": tok.id, "status": status_str, "id": msg_id})
    return results


async def dispatch_trusted_contact_sms(
    db: Session,
    *,
    journey: StopAlertJourney,
    stage: str,
    message_body: str,
) -> list[dict[str, Any]]:
    """Send SMS via Twilio only with explicit consent and real provider credentials. Never fake delivery."""
    if not journey.trusted_contact_sms_consent:
        return []

    contacts = (
        db.query(TrustedContact)
        .filter(TrustedContact.user_id == journey.user_id, TrustedContact.notify_on_sos.is_(True))
        .all()
    )
    if not contacts:
        return []

    settings = get_settings()
    sid = settings.twilio_account_sid.strip()
    token = settings.twilio_auth_token.strip()
    from_num = settings.twilio_from_number.strip()

    outcomes = []
    for c in contacts:
        if not (sid and token and from_num):
            db.add(
                AlertDeliveryLog(
                    journey_id=journey.id,
                    user_id=journey.user_id,
                    channel="sms_twilio",
                    stage=stage,
                    recipient=c.phone,
                    message_body=message_body,
                    provider_status="unconfigured",
                    provider_message_id=None,
                )
            )
            outcomes.append({
                "contact": c.name,
                "phone": c.phone,
                "delivered": False,
                "status": "unconfigured",
                "detail": "SMS provider (TWILIO_*) not configured in .env; delivery not claimed.",
            })
            continue

        status_str = "failed"
        provider_id = None
        delivered = False
        detail = "SMS request failed"
        try:
            url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
            async with httpx.AsyncClient(timeout=10.0, auth=(sid, token)) as client:
                resp = await client.post(url, data={"To": c.phone, "From": from_num, "Body": message_body})
            if resp.status_code in (200, 201):
                data = resp.json()
                status_str = "delivered_to_provider"
                provider_id = data.get("sid")
                delivered = True
                detail = f"Accepted by Twilio ({data.get('status')})"
            else:
                detail = f"Twilio returned HTTP {resp.status_code}"
        except Exception as exc:
            detail = str(exc)

        db.add(
            AlertDeliveryLog(
                journey_id=journey.id,
                user_id=journey.user_id,
                channel="sms_twilio",
                stage=stage,
                recipient=c.phone,
                message_body=message_body,
                provider_status=status_str,
                provider_message_id=provider_id,
            )
        )
        outcomes.append({
            "contact": c.name,
            "phone": c.phone,
            "delivered": delivered,
            "status": status_str,
            "provider_id": provider_id,
            "detail": detail,
        })
    return outcomes


async def _emit_stage_alert(
    db: Session,
    *,
    journey: StopAlertJourney,
    stage: str,
    distance_m: int,
    actor_entity: str,  # passenger | bus | system
    bus_number: Optional[str] = None,
    sms_trigger: bool = False,
) -> dict[str, Any]:
    title, body, spoken, spoken_parts = _voice_phrase(
        stage,
        distance_m,
        journey.language,
        journey.destination_name,
        dest_name_kn=journey.destination_name_kn,
        bus_number=bus_number,
    )

    db.add(
        Notification(
            user_id=journey.user_id,
            title=title,
            message=body,
            category="bus_approach" if actor_entity == "bus" else "system",
            related_id=journey.id,
        )
    )

    sms_results = []
    if sms_trigger and journey.trusted_contact_sms_consent:
        sms_results = await dispatch_trusted_contact_sms(
            db,
            journey=journey,
            stage=stage,
            message_body=f"CityConnect AI Alert ({journey.destination_name}): {body}",
        )

    push_results = await dispatch_android_push(
        db,
        user_id=journey.user_id,
        journey_id=journey.id,
        stage=stage,
        title=title,
        body=body,
        data={
            "journey_id": journey.id,
            "stage": stage,
            "spoken": spoken,
            "spoken_parts": spoken_parts,
            "language": journey.language,
            "actor": actor_entity,
        },
    )

    event_payload = {
        "event": "stop_alert_triggered",
        "journey_id": journey.id,
        "mode": journey.mode,
        "actor": actor_entity,
        "stage": stage,
        "distance_m": distance_m,
        "title": title,
        "message": body,
        "spoken_text": spoken,
        "spoken_parts": spoken_parts,
        "language": journey.language,
        "voice_muted": journey.voice_muted,
        "sms_results": sms_results,
        "push_results": push_results,
    }
    await ws_manager.broadcast_room(f"user:{journey.user_id}", event_payload)
    db.add(
        AlertDeliveryLog(
            journey_id=journey.id,
            user_id=journey.user_id,
            channel="websocket",
            stage=stage,
            recipient=f"user:{journey.user_id}",
            message_body=body,
            provider_status="delivered_to_provider",
        )
    )
    return event_payload


async def evaluate_journey_alerts(
    db: Session,
    journey: StopAlertJourney,
    *,
    user_lat: Optional[float] = None,
    user_lng: Optional[float] = None,
    speed_mps: Optional[float] = None,
    bus_override: Optional[Bus] = None,
) -> dict[str, Any]:
    """Compute real passenger & bus distances to selected stop and trigger deduplicated alerts."""
    now = datetime.now(timezone.utc)
    thresholds = sorted(json.loads(journey.thresholds_m_json or "[500, 100]"), reverse=True)
    triggered = json.loads(journey.triggered_stages_json or "[]")
    triggered_set = set(triggered)
    emitted_alerts: list[dict[str, Any]] = []

    # 1. Passenger GPS evaluation
    if user_lat is not None and user_lng is not None:
        journey.last_user_lat = user_lat
        journey.last_user_lng = user_lng
        journey.last_update_at = now
        dist_m = round(haversine_km(user_lat, user_lng, journey.dest_lat, journey.dest_lng) * 1000.0)
        journey.last_distance_m = float(dist_m)
        speed_kmh = (speed_mps * 3.6) if speed_mps else None
        journey.last_eta_min = estimate_eta_minutes(dist_m / 1000.0, speed_kmh=speed_kmh, default_kmh=22.0)

        if dist_m <= 60:
            stage = "passenger_arrived"
            if stage not in triggered_set:
                triggered.append(stage)
                triggered_set.add(stage)
                journey.status = "arrived"
                journey.ended_at = now
                emitted_alerts.append(
                    await _emit_stage_alert(
                        db,
                        journey=journey,
                        stage=stage,
                        distance_m=dist_m,
                        actor_entity="passenger",
                        sms_trigger=True,
                    )
                )
        else:
            # Check largest crossed threshold first, marking intermediate larger ones to avoid spam
            crossed = [t for t in thresholds if dist_m <= t]
            if crossed:
                target_t = min(crossed)  # tightest threshold reached right now (e.g., 500m)
                stage = f"passenger_{target_t}m"
                if stage not in triggered_set:
                    # Mark any skipped coarser thresholds as seen so they don't fire later
                    for t in crossed:
                        k = f"passenger_{t}m"
                        if k not in triggered_set:
                            triggered.append(k)
                            triggered_set.add(k)
                    emitted_alerts.append(
                        await _emit_stage_alert(
                            db,
                            journey=journey,
                            stage=stage,
                            distance_m=target_t,
                            actor_entity="passenger",
                            sms_trigger=(target_t <= 500),
                        )
                    )

    # 2. Bus Passenger Mode: Real live Bus GPS evaluation (distinct from passenger GPS!)
    if journey.mode == "bus_passenger":
        bus = bus_override
        if not bus and journey.bus_id:
            bus = db.get(Bus, journey.bus_id)
        if not bus and journey.route_id:
            bus = (
                db.query(Bus)
                .filter(
                    Bus.route_id == journey.route_id,
                    Bus.is_tracking_active.is_(True),
                    Bus.last_lat.is_not(None),
                    Bus.last_lng.is_not(None),
                )
                .first()
            )
        if bus and bus.is_tracking_active and bus.last_lat is not None and bus.last_lng is not None:
            bus_dist_m = round(haversine_km(bus.last_lat, bus.last_lng, journey.dest_lat, journey.dest_lng) * 1000.0)
            journey.last_bus_distance_m = float(bus_dist_m)
            journey.last_eta_min = estimate_eta_minutes(bus_dist_m / 1000.0, speed_kmh=bus.last_speed_kmh, default_kmh=22.0)

            if bus_dist_m <= 100 and "bus_arrived_at_stop" not in triggered_set:
                triggered.append("bus_arrived_at_stop")
                triggered_set.add("bus_arrived_at_stop")
                if "bus_approaching_stop" not in triggered_set:
                    triggered.append("bus_approaching_stop")
                    triggered_set.add("bus_approaching_stop")
                emitted_alerts.append(
                    await _emit_stage_alert(
                        db,
                        journey=journey,
                        stage="bus_arrived_at_stop",
                        distance_m=bus_dist_m,
                        actor_entity="bus",
                        bus_number=bus.bus_number,
                    )
                )
            elif bus_dist_m <= 800 and "bus_approaching_stop" not in triggered_set:
                triggered.append("bus_approaching_stop")
                triggered_set.add("bus_approaching_stop")
                emitted_alerts.append(
                    await _emit_stage_alert(
                        db,
                        journey=journey,
                        stage="bus_approaching_stop",
                        distance_m=bus_dist_m,
                        actor_entity="bus",
                        bus_number=bus.bus_number,
                    )
                )

    journey.triggered_stages_json = json.dumps(triggered)
    db.commit()
    db.refresh(journey)
    return {
        "journey": serialize_journey(journey),
        "triggered_alerts": emitted_alerts,
    }


def serialize_journey(j: StopAlertJourney) -> dict[str, Any]:
    bus = j.bus
    bus_live = bool(bus and bus.is_tracking_active and bus.last_lat is not None and bus.last_lng is not None)
    return {
        "id": j.id,
        "user_id": j.user_id,
        "mode": j.mode,
        "destination_name": j.destination_name,
        "destination_name_kn": j.destination_name_kn,
        "dest_lat": j.dest_lat,
        "dest_lng": j.dest_lng,
        "bus_id": j.bus_id,
        "route_id": j.route_id,
        "stop_id": j.stop_id,
        "thresholds_m": json.loads(j.thresholds_m_json or "[500, 100]"),
        "triggered_stages": json.loads(j.triggered_stages_json or "[]"),
        "consent_granted": j.consent_granted,
        "trusted_contact_sms_consent": j.trusted_contact_sms_consent,
        "language": j.language,
        "voice_muted": j.voice_muted,
        "status": j.status,
        "last_user_lat": j.last_user_lat,
        "last_user_lng": j.last_user_lng,
        "last_distance_m": j.last_distance_m,
        "last_bus_distance_m": j.last_bus_distance_m,
        "last_eta_min": j.last_eta_min,
        "bus_tracking": {
            "bus_id": bus.id,
            "bus_number": bus.bus_number,
            "has_live_gps": bus_live,
            "latitude": bus.last_lat if bus_live else None,
            "longitude": bus.last_lng if bus_live else None,
            "speed_kmh": bus.last_speed_kmh if bus_live else None,
        }
        if bus
        else None,
        "started_at": j.started_at.isoformat(),
        "ended_at": j.ended_at.isoformat() if j.ended_at else None,
    }
