from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.chatbot import VERIFIED_HELPLINES
from backend.config import get_settings
from backend.database import get_db
from backend.maps_service import haversine_km
from backend.models import CityPlace, CivicReport, GovernmentService, User

router = APIRouter(prefix="/api/city", tags=["City Info, Services & Civic Reports"])

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


@router.get("/places")
def list_city_places(
    category: Optional[str] = None,
    q: Optional[str] = None,
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lng: Optional[float] = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
):
    query = db.query(CityPlace)
    if category and category.lower() != "all":
        query = query.filter(CityPlace.category == category)
    rows = query.all()
    out = []
    for p in rows:
        if q:
            ql = q.strip().lower()
            if ql not in p.name.lower() and ql not in p.address.lower() and ql not in p.category.lower():
                continue
        dist = round(haversine_km(lat, lng, p.latitude, p.longitude), 2) if (lat is not None and lng is not None) else None
        out.append(
            {
                "id": p.id,
                "name": p.name,
                "name_kn": p.name_kn,
                "category": p.category,
                "address": p.address,
                "phone": p.phone,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "is_verified": p.is_verified,
                "description": p.description,
                "website_url": p.website_url,
                "distance_km": dist,
                "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={p.latitude},{p.longitude}",
            }
        )
    if lat is not None and lng is not None:
        out.sort(key=lambda x: x["distance_km"] if x["distance_km"] is not None else 9999)
    return out


@router.get("/services")
def list_government_services(db: Session = Depends(get_db)):
    rows = db.query(GovernmentService).all()
    return [
        {
            "id": g.id,
            "slug": g.slug,
            "title": g.title,
            "title_kn": g.title_kn,
            "category": g.category,
            "summary": g.summary,
            "required_documents": g.required_documents,
            "official_portal_url": g.official_portal_url,
            "helpline": g.helpline,
            "is_verified": g.is_verified,
            "submission_notice": "CityConnect AI provides verified information and official portal links only. Applications are submitted on official government portals.",
        }
        for g in rows
    ]


@router.get("/emergency-helplines")
def get_emergency_helplines():
    return {
        "disclaimer": "For life-threatening emergencies, call official national emergency services directly via telephone.",
        "helplines": VERIFIED_HELPLINES,
    }


@router.get("/reports/my")
def my_civic_reports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(CivicReport)
        .filter(CivicReport.user_id == user.id)
        .order_by(CivicReport.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "category": r.category,
            "description": r.description,
            "location_text": r.location_text,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "photo_path": r.photo_path,
            "status": r.status,
            "admin_note": r.admin_note,
            "management_notice": "Application-managed civic report tracked by CityConnect administrators (no direct municipal API integration).",
            "created_at": r.created_at.isoformat(),
            "updated_at": r.updated_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/reports", status_code=status.HTTP_201_CREATED)
async def create_civic_report(
    category: str = Form(..., min_length=2, max_length=64),
    description: str = Form(..., min_length=5, max_length=2000),
    location_text: str = Form(..., min_length=3, max_length=255),
    latitude: Optional[float] = Form(default=None),
    longitude: Optional[float] = Form(default=None),
    photo: Optional[UploadFile] = File(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    saved_photo_path: Optional[str] = None
    if photo and photo.filename:
        ext = Path(photo.filename).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            raise HTTPException(status_code=400, detail="Only JPG, PNG, and WEBP images are allowed")
        content = await photo.read()
        if len(content) > settings.max_upload_bytes:
            raise HTTPException(status_code=400, detail="Uploaded image exceeds 5 MB limit")
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        safe_name = f"report_{uuid.uuid4().hex}{ext}"
        dest = settings.upload_dir / safe_name
        dest.write_bytes(content)
        saved_photo_path = f"/uploads/{safe_name}"

    report = CivicReport(
        user_id=user.id,
        category=category.strip(),
        description=description.strip(),
        location_text=location_text.strip(),
        latitude=latitude,
        longitude=longitude,
        photo_path=saved_photo_path,
        status="Submitted",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return {
        "id": report.id,
        "category": report.category,
        "description": report.description,
        "location_text": report.location_text,
        "photo_path": report.photo_path,
        "status": report.status,
        "management_notice": "Saved as an application-managed civic report. Not directly transmitted to municipal departments unless connected.",
        "created_at": report.created_at.isoformat(),
    }
