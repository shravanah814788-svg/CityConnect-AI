from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    record_audit_log,
    verify_password,
)
from backend.database import get_db
from backend.models import Driver, Notification, TrustedContact, User, UserPreference
from backend.schemas import (
    TrustedContactCreate,
    UserLogin,
    UserPreferenceUpdate,
    UserProfileUpdate,
    UserRegister,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & Profile"])


def _serialize_user(user: User, db: Session) -> dict:
    pref = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if not pref:
        pref = UserPreference(user_id=user.id, theme="dark", language=user.preferred_language)
        db.add(pref)
        db.commit()
        db.refresh(pref)

    driver_info = None
    if user.role in ("bus_driver", "ambulance_driver"):
        drv = db.query(Driver).filter(Driver.user_id == user.id).first()
        if drv:
            driver_info = {
                "id": drv.id,
                "driver_type": drv.driver_type,
                "license_number": drv.license_number,
                "badge_id": drv.badge_id,
                "is_verified": drv.is_verified,
                "is_on_duty": drv.is_on_duty,
                "current_status": drv.current_status,
            }

    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "preferred_language": user.preferred_language,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
        "driver": driver_info,
        "preferences": {
            "theme": pref.theme,
            "language": pref.language,
            "high_contrast": pref.high_contrast,
            "large_text": pref.large_text,
            "voice_rate": pref.voice_rate,
            "location_sharing_opt_in": pref.location_sharing_opt_in,
            "bus_approach_alerts": pref.bus_approach_alerts,
        },
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegister, request: Request, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=400, detail="Email is already registered")

    if payload.role in ("bus_driver", "ambulance_driver") and not (payload.license_number and payload.license_number.strip()):
        raise HTTPException(status_code=400, detail="Driver license number is required for driver registration")

    user = User(
        full_name=payload.full_name.strip(),
        email=payload.email,
        phone=payload.phone.strip() if payload.phone else None,
        password_hash=hash_password(payload.password),
        role=payload.role,
        preferred_language=payload.preferred_language,
    )
    db.add(user)
    db.flush()

    db.add(UserPreference(user_id=user.id, theme="dark", language=payload.preferred_language))

    if payload.role in ("bus_driver", "ambulance_driver"):
        d_type = "bus" if payload.role == "bus_driver" else "ambulance"
        db.add(
            Driver(
                user_id=user.id,
                driver_type=d_type,
                license_number=payload.license_number.strip(),
                badge_id=payload.badge_id.strip() if payload.badge_id else None,
                is_verified=False,  # Must be verified by Admin before dispatching/driving
                is_on_duty=False,
                current_status="pending_verification",
            )
        )

    db.commit()
    db.refresh(user)
    record_audit_log(
        db,
        actor_user_id=user.id,
        action="user_registered",
        resource_type="user",
        resource_id=user.id,
        details={"role": user.role},
        request=request,
    )
    token = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user, db)}


@router.post("/login")
def login_user(payload: UserLogin, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        record_audit_log(
            db,
            actor_user_id=user.id if user else None,
            action="login_failed",
            resource_type="auth",
            details={"email": email},
            request=request,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

    token = create_access_token(user)
    record_audit_log(db, actor_user_id=user.id, action="login_success", resource_type="auth", request=request)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user, db)}


@router.get("/me")
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_user(user, db)


@router.put("/profile")
def update_profile(payload: UserProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.preferred_language is not None:
        user.preferred_language = payload.preferred_language
        pref = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
        if pref:
            pref.language = payload.preferred_language
    db.commit()
    db.refresh(user)
    return _serialize_user(user, db)


@router.put("/preferences")
def update_preferences(payload: UserPreferenceUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if not pref:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
    for field in ("theme", "language", "high_contrast", "large_text", "voice_rate", "location_sharing_opt_in", "bus_approach_alerts"):
        val = getattr(payload, field)
        if val is not None:
            setattr(pref, field, val)
    if payload.language is not None:
        user.preferred_language = payload.language
    db.commit()
    return _serialize_user(user, db)["preferences"]


@router.get("/trusted-contacts")
def list_trusted_contacts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(TrustedContact).filter(TrustedContact.user_id == user.id).order_by(TrustedContact.id.desc()).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "phone": r.phone,
            "relationship": r.relationship_label,
            "notify_on_sos": r.notify_on_sos,
            "share_live_location": r.share_live_location,
        }
        for r in rows
    ]


@router.post("/trusted-contacts", status_code=status.HTTP_201_CREATED)
def add_trusted_contact(payload: TrustedContactCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contact = TrustedContact(
        user_id=user.id,
        name=payload.name.strip(),
        phone=payload.phone.strip(),
        relationship_label=payload.relationship.strip(),
        notify_on_sos=payload.notify_on_sos,
        share_live_location=payload.share_live_location,
    )
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return {
        "id": contact.id,
        "name": contact.name,
        "phone": contact.phone,
        "relationship": contact.relationship_label,
        "notify_on_sos": contact.notify_on_sos,
        "share_live_location": contact.share_live_location,
    }


@router.delete("/trusted-contacts/{contact_id}")
def delete_trusted_contact(contact_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contact = db.query(TrustedContact).filter(TrustedContact.id == contact_id, TrustedContact.user_id == user.id).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Trusted contact not found")
    db.delete(contact)
    db.commit()
    return {"deleted": True}


@router.get("/notifications")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "related_id": n.related_id,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"ok": True}
