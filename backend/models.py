from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from backend.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(160), unique=True, index=True, nullable=False)
    phone = Column(String(32), nullable=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="passenger", index=True)
    preferred_language = Column(String(8), nullable=False, default="en")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    driver_profile = relationship("Driver", back_populates="user", uselist=False, cascade="all, delete-orphan")
    preferences = relationship("UserPreference", back_populates="user", uselist=False, cascade="all, delete-orphan")
    trusted_contacts = relationship("TrustedContact", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")
    favourite_routes = relationship("FavouriteRoute", back_populates="user", cascade="all, delete-orphan")
    chat_sessions = relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")


class Driver(Base):
    __tablename__ = "drivers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    driver_type = Column(String(24), nullable=False, index=True)  # bus | ambulance
    license_number = Column(String(64), nullable=False)
    badge_id = Column(String(64), nullable=True)
    is_verified = Column(Boolean, nullable=False, default=False)
    is_on_duty = Column(Boolean, nullable=False, default=False)
    current_status = Column(String(32), nullable=False, default="offline")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="driver_profile")
    bus = relationship("Bus", back_populates="driver", uselist=False)
    ambulance = relationship("Ambulance", back_populates="driver", uselist=False)


class BusRoute(Base):
    __tablename__ = "bus_routes"

    id = Column(Integer, primary_key=True, index=True)
    route_code = Column(String(32), unique=True, index=True, nullable=False)
    name = Column(String(160), nullable=False)
    name_kn = Column(String(160), nullable=True)
    origin = Column(String(140), nullable=False)
    destination = Column(String(140), nullable=False)
    direction = Column(String(64), nullable=False, default="Outbound")
    polyline_json = Column(Text, nullable=True)
    estimated_duration_min = Column(Integer, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    stops = relationship("BusStop", back_populates="route", order_by="BusStop.stop_order", cascade="all, delete-orphan")
    buses = relationship("Bus", back_populates="route")


class BusStop(Base):
    __tablename__ = "bus_stops"

    id = Column(Integer, primary_key=True, index=True)
    route_id = Column(Integer, ForeignKey("bus_routes.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(140), nullable=False, index=True)
    name_kn = Column(String(140), nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    stop_order = Column(Integer, nullable=False, default=1)
    landmark = Column(String(180), nullable=True)

    route = relationship("BusRoute", back_populates="stops")


class Bus(Base):
    __tablename__ = "buses"

    id = Column(Integer, primary_key=True, index=True)
    bus_number = Column(String(40), unique=True, index=True, nullable=False)
    registration_number = Column(String(64), unique=True, nullable=False)
    driver_id = Column(Integer, ForeignKey("drivers.id", ondelete="SET NULL"), nullable=True, index=True)
    route_id = Column(Integer, ForeignKey("bus_routes.id", ondelete="SET NULL"), nullable=True, index=True)
    capacity = Column(Integer, nullable=False, default=45)
    operating_status = Column(String(32), nullable=False, default="idle")  # active, idle, maintenance, offline
    availability = Column(String(32), nullable=False, default="available")  # available, crowded, full, out_of_service
    is_tracking_active = Column(Boolean, nullable=False, default=False)
    last_lat = Column(Float, nullable=True)
    last_lng = Column(Float, nullable=True)
    last_speed_kmh = Column(Float, nullable=True)
    last_heading = Column(Float, nullable=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    driver = relationship("Driver", back_populates="bus")
    route = relationship("BusRoute", back_populates="buses")


class Ambulance(Base):
    __tablename__ = "ambulances"

    id = Column(Integer, primary_key=True, index=True)
    vehicle_number = Column(String(48), unique=True, index=True, nullable=False)
    provider_name = Column(String(140), nullable=False)
    driver_id = Column(Integer, ForeignKey("drivers.id", ondelete="SET NULL"), nullable=True, index=True)
    vehicle_type = Column(String(24), nullable=False, default="ALS")  # BLS, ALS, ICU
    is_verified = Column(Boolean, nullable=False, default=False)
    availability_status = Column(String(32), nullable=False, default="available")  # available, assigned, on_the_way, arrived, offline
    is_tracking_active = Column(Boolean, nullable=False, default=False)
    last_lat = Column(Float, nullable=True)
    last_lng = Column(Float, nullable=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    driver = relationship("Driver", back_populates="ambulance")
    emergency_requests = relationship("EmergencyRequest", back_populates="ambulance")


class EmergencyRequest(Base):
    __tablename__ = "emergency_requests"

    id = Column(Integer, primary_key=True, index=True)
    requester_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    ambulance_id = Column(Integer, ForeignKey("ambulances.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_driver_id = Column(Integer, ForeignKey("drivers.id", ondelete="SET NULL"), nullable=True, index=True)
    pickup_lat = Column(Float, nullable=False)
    pickup_lng = Column(Float, nullable=False)
    pickup_address = Column(String(255), nullable=True)
    location_source = Column(String(24), nullable=False, default="gps")  # gps | manual
    emergency_type = Column(String(64), nullable=False, default="medical")
    notes = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="pending", index=True)
    # pending -> assigned -> on_the_way -> arrived -> completed | rejected | cancelled | escalated
    confirmed_by_driver = Column(Boolean, nullable=False, default=False)
    escalation_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    requester = relationship("User", foreign_keys=[requester_user_id])
    ambulance = relationship("Ambulance", back_populates="emergency_requests")
    assigned_driver = relationship("Driver", foreign_keys=[assigned_driver_id])


class TrackingSession(Base):
    __tablename__ = "tracking_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(32), nullable=False)
    vehicle_type = Column(String(24), nullable=False)  # bus | ambulance | user_sos
    vehicle_id = Column(Integer, nullable=True)
    emergency_request_id = Column(Integer, ForeignKey("emergency_requests.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    consent_text = Column(String(255), nullable=False)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)


class LiveLocationUpdate(Base):
    __tablename__ = "live_location_updates"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("tracking_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    vehicle_type = Column(String(24), nullable=False)  # bus | ambulance | user_sos
    vehicle_id = Column(Integer, nullable=True)
    emergency_request_id = Column(Integer, ForeignKey("emergency_requests.id", ondelete="SET NULL"), nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    accuracy_m = Column(Float, nullable=True)
    speed_mps = Column(Float, nullable=True)
    heading = Column(Float, nullable=True)
    consent_granted = Column(Boolean, nullable=False, default=True)
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class TrustedContact(Base):
    __tablename__ = "trusted_contacts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    phone = Column(String(32), nullable=False)
    relationship_label = Column("relationship", String(64), nullable=False, default="Family")
    notify_on_sos = Column(Boolean, nullable=False, default=True)
    share_live_location = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="trusted_contacts")


class FavouriteRoute(Base):
    __tablename__ = "favourite_routes"
    __table_args__ = (UniqueConstraint("user_id", "route_id", name="uq_user_fav_route"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    route_id = Column(Integer, ForeignKey("bus_routes.id", ondelete="CASCADE"), nullable=False)
    stop_id = Column(Integer, ForeignKey("bus_stops.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="favourite_routes")
    route = relationship("BusRoute")
    stop = relationship("BusStop")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    category = Column(String(32), nullable=False, default="system")  # bus_approach | emergency | system | report
    related_id = Column(Integer, nullable=True)
    is_read = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="notifications")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    theme = Column(String(16), nullable=False, default="dark")  # dark | light
    language = Column(String(8), nullable=False, default="en")  # en | kn
    high_contrast = Column(Boolean, nullable=False, default=False)
    large_text = Column(Boolean, nullable=False, default=False)
    voice_rate = Column(Float, nullable=False, default=1.0)
    location_sharing_opt_in = Column(Boolean, nullable=False, default=False)
    bus_approach_alerts = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="preferences")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(80), nullable=False, index=True)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(String(64), nullable=True)
    details_json = Column(Text, nullable=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(160), nullable=False, default="CityConnect AI Chat")
    language = Column(String(8), nullable=False, default="en")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session", order_by="ChatMessage.created_at", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    sender = Column(String(16), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    model_used = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    session = relationship("ChatSession", back_populates="messages")


class CityPlace(Base):
    __tablename__ = "city_places"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False, index=True)
    name_kn = Column(String(160), nullable=True)
    category = Column(String(64), nullable=False, index=True)
    address = Column(String(255), nullable=False)
    phone = Column(String(48), nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    is_verified = Column(Boolean, nullable=False, default=True)
    description = Column(Text, nullable=True)
    website_url = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class GovernmentService(Base):
    __tablename__ = "government_services"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(64), unique=True, nullable=False, index=True)
    title = Column(String(160), nullable=False)
    title_kn = Column(String(160), nullable=True)
    category = Column(String(64), nullable=False)
    summary = Column(Text, nullable=False)
    required_documents = Column(Text, nullable=False)
    official_portal_url = Column(String(255), nullable=False)
    helpline = Column(String(64), nullable=True)
    is_verified = Column(Boolean, nullable=False, default=True)


class CivicReport(Base):
    __tablename__ = "civic_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(64), nullable=False, index=True)
    description = Column(Text, nullable=False)
    location_text = Column(String(255), nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    photo_path = Column(String(255), nullable=True)
    status = Column(String(32), nullable=False, default="Submitted", index=True)  # Submitted | In Progress | Resolved
    admin_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class StopAlertJourney(Base):
    __tablename__ = "stop_alert_journeys"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    mode = Column(String(32), nullable=False, default="destination")  # destination | bus_passenger | blind_mode
    destination_name = Column(String(180), nullable=False)
    destination_name_kn = Column(String(180), nullable=True)
    dest_lat = Column(Float, nullable=False)
    dest_lng = Column(Float, nullable=False)
    bus_id = Column(Integer, ForeignKey("buses.id", ondelete="SET NULL"), nullable=True, index=True)
    route_id = Column(Integer, ForeignKey("bus_routes.id", ondelete="SET NULL"), nullable=True, index=True)
    stop_id = Column(Integer, ForeignKey("bus_stops.id", ondelete="SET NULL"), nullable=True, index=True)
    thresholds_m_json = Column(Text, nullable=False, default="[500, 100]")
    triggered_stages_json = Column(Text, nullable=False, default="[]")
    consent_granted = Column(Boolean, nullable=False, default=True)
    trusted_contact_sms_consent = Column(Boolean, nullable=False, default=True)
    language = Column(String(12), nullable=False, default="kn+en")
    voice_muted = Column(Boolean, nullable=False, default=False)
    status = Column(String(32), nullable=False, default="active", index=True)  # active | arrived | stopped | signal_lost
    last_user_lat = Column(Float, nullable=True)
    last_user_lng = Column(Float, nullable=True)
    last_distance_m = Column(Float, nullable=True)
    last_bus_distance_m = Column(Float, nullable=True)
    last_eta_min = Column(Integer, nullable=True)
    last_update_at = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User")
    bus = relationship("Bus")
    route = relationship("BusRoute")
    stop = relationship("BusStop")


class DevicePushToken(Base):
    __tablename__ = "device_push_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    platform = Column(String(24), nullable=False, default="android")  # android | web
    push_token = Column(String(255), nullable=False, unique=True)
    device_name = Column(String(120), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AlertDeliveryLog(Base):
    __tablename__ = "alert_delivery_logs"

    id = Column(Integer, primary_key=True, index=True)
    journey_id = Column(Integer, ForeignKey("stop_alert_journeys.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(32), nullable=False)  # in_app | push_android | sms_twilio | websocket
    stage = Column(String(48), nullable=False)
    recipient = Column(String(160), nullable=True)
    message_body = Column(Text, nullable=False)
    provider_status = Column(String(40), nullable=False)  # delivered_to_provider | failed | unconfigured
    provider_message_id = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
