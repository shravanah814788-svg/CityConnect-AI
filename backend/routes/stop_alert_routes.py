from __future__ import annotations

import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.alert_service import (
    _emit_stage_alert,
    dispatch_trusted_contact_sms,
    evaluate_journey_alerts,
    serialize_journey,
)
from backend.auth import get_current_user, record_audit_log
from backend.database import get_db
from backend.models import AlertDeliveryLog, Bus, BusStop, DevicePushToken, StopAlertJourney, User
from backend.schemas import (
    PushTokenRegister,
    StopAlertJourneyCreate,
    StopAlertJourneyUpdate,
    StopAlertLocationIn,
)

router = APIRouter(prefix="/api/stop-alerts", tags=["Person Stop Alert System"])


@router.get("/defaults")
def get_stop_alert_defaults():
    return {
        "first_alert_distance_m": 500,
        "thresholds_m": [500, 100],
        "voice_language": "kn+en",
        "trusted_contact_sms_enabled": True,
    }


@router.post("/push-token")
def register_push_token(
    payload: PushTokenRegister,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = db.query(DevicePushToken).filter(DevicePushToken.push_token == payload.push_token.strip()).first()
    if existing:
        existing.user_id = user.id
        existing.platform = payload.platform
        existing.device_name = payload.device_name
        existing.is_active = True
    else:
        db.add(
            DevicePushToken(
                user_id=user.id,
                platform=payload.platform,
                push_token=payload.push_token.strip(),
                device_name=payload.device_name,
                is_active=True,
            )
        )
    db.commit()
    return {"registered": True, "platform": payload.platform}


@router.post("/journeys", status_code=status.HTTP_201_CREATED)
async def start_stop_alert_journey(
    payload: StopAlertJourneyCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.consent_granted:
        raise HTTPException(status_code=400, detail="Explicit GPS consent is required to start Stop Alerts.")

    dest_name = payload.destination_name.strip()
    dest_name_kn = payload.destination_name_kn.strip() if payload.destination_name_kn else None
    dest_lat = payload.dest_lat
    dest_lng = payload.dest_lng
    route_id = payload.route_id

    if payload.stop_id is not None:
        stop = db.get(BusStop, payload.stop_id)
        if not stop:
            raise HTTPException(status_code=404, detail="Selected bus stop not found")
        dest_name = stop.name
        dest_name_kn = stop.name_kn or dest_name_kn
        dest_lat = stop.latitude
        dest_lng = stop.longitude
        route_id = route_id or stop.route_id

    if payload.bus_id is not None and not db.get(Bus, payload.bus_id):
        raise HTTPException(status_code=404, detail="Selected bus not found")

    # End any previous active stop-alert journey for this user
    now = datetime.now(timezone.utc)
    active_prev = (
        db.query(StopAlertJourney)
        .filter(StopAlertJourney.user_id == user.id, StopAlertJourney.status == "active")
        .all()
    )
    for prev in active_prev:
        prev.status = "stopped"
        prev.ended_at = now

    journey = StopAlertJourney(
        user_id=user.id,
        mode=payload.mode,
        destination_name=dest_name,
        destination_name_kn=dest_name_kn,
        dest_lat=dest_lat,
        dest_lng=dest_lng,
        bus_id=payload.bus_id,
        route_id=route_id,
        stop_id=payload.stop_id,
        thresholds_m_json=json.dumps(payload.thresholds_m),
        triggered_stages_json="[]",
        consent_granted=True,
        trusted_contact_sms_consent=payload.trusted_contact_sms_consent,
        language=payload.language,
        voice_muted=payload.voice_muted,
        status="active",
    )
    db.add(journey)
    db.flush()

    start_sms_results = []
    if payload.trusted_contact_sms_consent:
        start_sms_results = await dispatch_trusted_contact_sms(
            db,
            journey=journey,
            stage="journey_started",
            message_body=f"CityConnect AI: {user.full_name} started a Stop Alert journey to {dest_name}.",
        )

    db.commit()
    db.refresh(journey)

    record_audit_log(
        db,
        actor_user_id=user.id,
        action="stop_alert_started",
        resource_type="stop_alert_journey",
        resource_id=journey.id,
        details={"mode": journey.mode, "destination": journey.destination_name, "thresholds_m": payload.thresholds_m},
        request=request,
    )

    return {
        "journey": serialize_journey(journey),
        "start_sms_results": start_sms_results,
    }


@router.get("/journeys")
def list_my_journeys(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(StopAlertJourney)
        .filter(StopAlertJourney.user_id == user.id)
        .order_by(StopAlertJourney.started_at.desc())
        .limit(20)
        .all()
    )
    return [serialize_journey(j) for j in rows]


@router.get("/journeys/active")
def get_active_journey(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    j = (
        db.query(StopAlertJourney)
        .filter(StopAlertJourney.user_id == user.id, StopAlertJourney.status == "active")
        .order_by(StopAlertJourney.started_at.desc())
        .first()
    )
    if not j:
        return {"active": False, "journey": None}
    return {"active": True, "journey": serialize_journey(j)}


@router.patch("/journeys/{journey_id}")
def update_journey_settings(
    journey_id: int,
    payload: StopAlertJourneyUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    j = db.get(StopAlertJourney, journey_id)
    if not j or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="Stop alert journey not found")
    if payload.voice_muted is not None:
        j.voice_muted = payload.voice_muted
    if payload.language is not None:
        j.language = payload.language
    if payload.thresholds_m is not None:
        cleaned = sorted({int(x) for x in payload.thresholds_m if 50 <= int(x) <= 10000}, reverse=True)
        if cleaned:
            j.thresholds_m_json = json.dumps(cleaned)
    db.commit()
    db.refresh(j)
    return serialize_journey(j)


@router.post("/journeys/{journey_id}/location")
async def update_journey_location(
    journey_id: int,
    payload: StopAlertLocationIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    j = db.get(StopAlertJourney, journey_id)
    if not j or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="Stop alert journey not found")
    if j.status != "active":
        raise HTTPException(status_code=400, detail=f"Journey is '{j.status}', not active")

    return await evaluate_journey_alerts(
        db,
        j,
        user_lat=payload.latitude,
        user_lng=payload.longitude,
        speed_mps=payload.speed_mps,
    )


@router.post("/journeys/{journey_id}/signal-lost")
async def report_gps_signal_lost(
    journey_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    j = db.get(StopAlertJourney, journey_id)
    if not j or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="Stop alert journey not found")
    if j.status != "active":
        return {"ok": True, "status": j.status}

    triggered = json.loads(j.triggered_stages_json or "[]")
    if "signal_lost" not in triggered:
        triggered.append("signal_lost")
        j.triggered_stages_json = json.dumps(triggered)
        alert = await _emit_stage_alert(
            db,
            journey=j,
            stage="signal_lost",
            distance_m=int(j.last_distance_m or 0),
            actor_entity="system",
        )
        db.commit()
        return {"ok": True, "alert": alert}
    return {"ok": True, "deduplicated": True}


@router.post("/journeys/{journey_id}/stop")
def stop_journey(
    journey_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    j = db.get(StopAlertJourney, journey_id)
    if not j or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="Stop alert journey not found")
    j.status = "stopped"
    j.ended_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(j)
    return serialize_journey(j)


@router.get("/journeys/{journey_id}/delivery-logs")
def get_journey_delivery_logs(
    journey_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    j = db.get(StopAlertJourney, journey_id)
    if not j or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="Stop alert journey not found")
    logs = (
        db.query(AlertDeliveryLog)
        .filter(AlertDeliveryLog.journey_id == journey_id)
        .order_by(AlertDeliveryLog.created_at.desc())
        .all()
    )
    return [
        {
            "id": l.id,
            "channel": l.channel,
            "stage": l.stage,
            "recipient": l.recipient,
            "message_body": l.message_body,
            "provider_status": l.provider_status,
            "provider_message_id": l.provider_message_id,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
