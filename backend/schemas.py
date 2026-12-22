from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


UserRole = Literal["passenger", "bus_driver", "ambulance_driver", "visually_impaired", "admin"]
PublicRegisterRole = Literal["passenger", "bus_driver", "ambulance_driver", "visually_impaired"]
LanguageCode = Literal["en", "kn"]
StopAlertLanguageCode = Literal["en", "kn", "kn+en"]


class UserRegister(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    role: PublicRegisterRole = "passenger"
    preferred_language: LanguageCode = "en"
    license_number: Optional[str] = Field(default=None, max_length=64)
    badge_id: Optional[str] = Field(default=None, max_length=64)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        val = v.strip().lower()
        if "@" not in val or "." not in val.split("@")[-1]:
            raise ValueError("Invalid email address")
        return val


class UserLogin(BaseModel):
    email: str
    password: str = Field(min_length=1)


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=32)
    preferred_language: Optional[LanguageCode] = None


class UserPreferenceUpdate(BaseModel):
    theme: Optional[Literal["dark", "light"]] = None
    language: Optional[LanguageCode] = None
    high_contrast: Optional[bool] = None
    large_text: Optional[bool] = None
    voice_rate: Optional[float] = Field(default=None, ge=0.5, le=2.0)
    location_sharing_opt_in: Optional[bool] = None
    bus_approach_alerts: Optional[bool] = None


class TrustedContactCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=5, max_length=32)
    relationship: str = Field(default="Family", max_length=64)
    notify_on_sos: bool = True
    share_live_location: bool = True


class BusRouteStopIn(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    name_kn: Optional[str] = Field(default=None, max_length=140)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    stop_order: int = Field(ge=1)
    landmark: Optional[str] = Field(default=None, max_length=180)


class BusRouteCreate(BaseModel):
    route_code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    name_kn: Optional[str] = Field(default=None, max_length=160)
    origin: str = Field(min_length=2, max_length=140)
    destination: str = Field(min_length=2, max_length=140)
    direction: str = Field(default="Outbound", max_length=64)
    estimated_duration_min: Optional[int] = Field(default=None, ge=1, le=600)
    stops: list[BusRouteStopIn] = Field(default_factory=list)


class BusCreate(BaseModel):
    bus_number: str = Field(min_length=1, max_length=40)
    registration_number: str = Field(min_length=3, max_length=64)
    route_id: Optional[int] = None
    driver_id: Optional[int] = None
    capacity: int = Field(default=45, ge=5, le=150)


class BusUpdate(BaseModel):
    bus_number: Optional[str] = Field(default=None, min_length=1, max_length=40)
    registration_number: Optional[str] = Field(default=None, min_length=3, max_length=64)
    route_id: Optional[int] = None
    driver_id: Optional[int] = None
    capacity: Optional[int] = Field(default=None, ge=5, le=150)
    operating_status: Optional[Literal["active", "idle", "maintenance", "offline"]] = None
    availability: Optional[Literal["available", "crowded", "full", "out_of_service"]] = None


class BusDriverStatusUpdate(BaseModel):
    operating_status: Optional[Literal["active", "idle", "maintenance", "offline"]] = None
    availability: Optional[Literal["available", "crowded", "full", "out_of_service"]] = None


class FavouriteRouteCreate(BaseModel):
    route_id: int
    stop_id: Optional[int] = None


class AmbulanceCreate(BaseModel):
    vehicle_number: str = Field(min_length=3, max_length=48)
    provider_name: str = Field(min_length=2, max_length=140)
    driver_id: Optional[int] = None
    vehicle_type: Literal["BLS", "ALS", "ICU"] = "ALS"
    is_verified: bool = True


class EmergencyRequestCreate(BaseModel):
    pickup_lat: float = Field(ge=-90, le=90)
    pickup_lng: float = Field(ge=-180, le=180)
    pickup_address: Optional[str] = Field(default=None, max_length=255)
    location_source: Literal["gps", "manual"] = "gps"
    emergency_type: str = Field(default="medical", max_length=64)
    notes: Optional[str] = Field(default=None, max_length=1000)
    preferred_ambulance_id: Optional[int] = None
    consent_share_location: bool = True
    notify_trusted_contacts: bool = True


class EmergencyAssignRequest(BaseModel):
    ambulance_id: int


class AmbulanceDriverAction(BaseModel):
    action: Literal["accept", "reject", "on_the_way", "arrived", "completed"]
    note: Optional[str] = Field(default=None, max_length=500)


class EmergencyCancelRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)


class TrackingStartRequest(BaseModel):
    vehicle_type: Literal["bus", "ambulance", "user_sos"]
    vehicle_id: Optional[int] = None
    emergency_request_id: Optional[int] = None
    consent_granted: bool
    consent_text: str = Field(default="User explicitly consented to share live GPS location.", max_length=255)


class LocationUpdateIn(BaseModel):
    session_id: int
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_m: Optional[float] = Field(default=None, ge=0, le=10000)
    speed_mps: Optional[float] = Field(default=None, ge=0, le=150)
    heading: Optional[float] = Field(default=None, ge=0, le=360)


class ChatMessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: Optional[int] = None
    language: Optional[str] = Field(default="en", max_length=16)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)


class CityPlaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    name_kn: Optional[str] = Field(default=None, max_length=160)
    category: str = Field(min_length=2, max_length=64)
    address: str = Field(min_length=3, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=48)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    is_verified: bool = True
    description: Optional[str] = None
    website_url: Optional[str] = None


class AdminDriverVerifyUpdate(BaseModel):
    is_verified: bool


class AdminUserUpdate(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[UserRole] = None


class AdminReportUpdate(BaseModel):
    status: Literal["Submitted", "In Progress", "Resolved"]
    admin_note: Optional[str] = Field(default=None, max_length=1000)


class RouteCalcRequest(BaseModel):
    origin_lat: float = Field(ge=-90, le=90)
    origin_lng: float = Field(ge=-180, le=180)
    dest_lat: float = Field(ge=-90, le=90)
    dest_lng: float = Field(ge=-180, le=180)
    mode: Literal["WALK", "DRIVE"] = "WALK"
    language: LanguageCode = "en"


class TimestampOut(BaseModel):
    created_at: Optional[datetime] = None


class StopAlertJourneyCreate(BaseModel):
    mode: Literal["destination", "bus_passenger", "blind_mode"] = "destination"
    destination_name: str = Field(min_length=2, max_length=180)
    destination_name_kn: Optional[str] = Field(default=None, max_length=180)
    dest_lat: float = Field(ge=-90, le=90)
    dest_lng: float = Field(ge=-180, le=180)
    bus_id: Optional[int] = None
    route_id: Optional[int] = None
    stop_id: Optional[int] = None
    thresholds_m: list[int] = Field(default_factory=lambda: [500, 100])
    consent_granted: bool
    trusted_contact_sms_consent: bool = True
    language: StopAlertLanguageCode = "kn+en"
    voice_muted: bool = False

    @field_validator("thresholds_m")
    @classmethod
    def validate_thresholds(cls, v: list[int]) -> list[int]:
        cleaned = sorted({int(x) for x in v if 50 <= int(x) <= 10000}, reverse=True)
        return cleaned or [500, 100]


class StopAlertLocationIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_m: Optional[float] = Field(default=None, ge=0, le=10000)
    speed_mps: Optional[float] = Field(default=None, ge=0, le=150)


class StopAlertJourneyUpdate(BaseModel):
    voice_muted: Optional[bool] = None
    language: Optional[StopAlertLanguageCode] = None
    thresholds_m: Optional[list[int]] = None


class PushTokenRegister(BaseModel):
    platform: Literal["android", "web"] = "android"
    push_token: str = Field(min_length=10, max_length=255)
    device_name: Optional[str] = Field(default=None, max_length=120)
