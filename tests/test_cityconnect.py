from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure isolated test database before importing backend app
TEST_DB_FILE = Path(tempfile.gettempdir()) / "cityconnect_test_suite.db"
if TEST_DB_FILE.exists():
    TEST_DB_FILE.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.as_posix()}"
os.environ["SECRET_KEY"] = "test-suite-secret-key-at-least-32-chars"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GOOGLE_MAPS_SERVER_API_KEY"] = "secret-server-key-never-expose"
os.environ["GOOGLE_MAPS_BROWSER_KEY"] = ""

from backend.config import get_settings  # noqa: E402
get_settings.cache_clear()

from backend.database import SessionLocal, init_db  # noqa: E402
from backend.main import app  # noqa: E402
from backend.seed import seed_reference_data  # noqa: E402


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seed_reference_data(db, include_demo_accounts=True)
    with TestClient(app) as tc:
        yield tc
    if TEST_DB_FILE.exists():
        try:
            TEST_DB_FILE.unlink()
        except OSError:
            pass


def _login(client: TestClient, email: str, password: str) -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_health_and_secret_protection(client: TestClient):
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    pub = client.get("/api/maps/public-config")
    assert pub.status_code == 200
    body = pub.json()
    assert "secret-server-key-never-expose" not in str(body)
    assert body["google_maps_server_configured"] is True
    assert body["gemini_configured"] is False


def test_registration_rbac_and_profile(client: TestClient):
    # Register visually impaired user
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Meera Nair",
            "email": "meera.vi@example.com",
            "phone": "+919900112233",
            "password": "Password@123",
            "role": "visually_impaired",
            "preferred_language": "kn",
        },
    )
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Cannot access admin endpoints
    adm = client.get("/api/admin/stats", headers=headers)
    assert adm.status_code == 403

    # Add trusted contact & update accessibility prefs
    tc = client.post(
        "/api/auth/trusted-contacts",
        headers=headers,
        json={"name": "Ravi Nair", "phone": "+919900112244", "relationship": "Brother"},
    )
    assert tc.status_code == 201
    pref = client.put(
        "/api/auth/preferences",
        headers=headers,
        json={"high_contrast": True, "large_text": True, "voice_rate": 1.2},
    )
    assert pref.status_code == 200
    assert pref.json()["high_contrast"] is True


def test_bus_tracking_requires_verification_and_triggers_approach_alert(client: TestClient):
    # Register an unverified bus driver -> must be blocked from starting GPS tracking
    unverified = client.post(
        "/api/auth/register",
        json={
            "full_name": "Unverified Driver",
            "email": "unverified.bus@example.com",
            "password": "Password@123",
            "role": "bus_driver",
            "license_number": "DL-UNV-999",
        },
    )
    assert unverified.status_code == 201
    unv_headers = {"Authorization": f"Bearer {unverified.json()['access_token']}"}
    deny_track = client.post(
        "/api/tracking/start",
        headers=unv_headers,
        json={"vehicle_type": "bus", "consent_granted": True},
    )
    assert deny_track.status_code == 403

    # Passenger saves favourite route 1 stop 1 (Majestic: 12.9778, 77.5713)
    p_auth = _login(client, "passenger@cityconnect.local", "User@1234")
    p_headers = {"Authorization": f"Bearer {p_auth['access_token']}"}
    routes = client.get("/api/buses/routes").json()
    assert len(routes) >= 1
    first_route = routes[0]
    first_stop = first_route["stops"][0]
    fav = client.post(
        "/api/buses/favourites",
        headers=p_headers,
        json={"route_id": first_route["id"], "stop_id": first_stop["id"]},
    )
    assert fav.status_code == 201

    # Verified bus driver starts opt-in tracking and pushes real GPS near Majestic
    d_auth = _login(client, "busdriver@cityconnect.local", "Driver@1234")
    d_headers = {"Authorization": f"Bearer {d_auth['access_token']}"}
    start = client.post(
        "/api/tracking/start",
        headers=d_headers,
        json={"vehicle_type": "bus", "consent_granted": True},
    )
    assert start.status_code == 201
    sess_id = start.json()["session_id"]

    push = client.post(
        "/api/tracking/location",
        headers=d_headers,
        json={
            "session_id": sess_id,
            "latitude": first_stop["latitude"],
            "longitude": first_stop["longitude"],
            "accuracy_m": 8.0,
            "speed_mps": 7.0,
        },
    )
    assert push.status_code == 200

    # Live buses query returns live GPS + ETA
    live = client.get(
        f"/api/buses/live?only_active_gps=true&lat={first_stop['latitude']}&lng={first_stop['longitude']}"
    ).json()
    assert len(live) == 1
    assert live[0]["has_live_gps"] is True
    assert live[0]["eta_minutes"] >= 1

    # Passenger received approaching-bus notification
    notifs = client.get("/api/auth/notifications", headers=p_headers).json()
    assert any(n["category"] == "bus_approach" for n in notifs)

    # Stop tracking -> no longer live
    stop = client.post(f"/api/tracking/stop/{sess_id}", headers=d_headers)
    assert stop.status_code == 200
    assert stop.json()["is_active"] is False


def test_verified_ambulance_dispatch_workflow_never_fakes_dispatch(client: TestClient):
    p_auth = _login(client, "passenger@cityconnect.local", "User@1234")
    p_headers = {"Authorization": f"Bearer {p_auth['access_token']}"}

    # Create emergency request -> MUST start pending and unconfirmed
    er = client.post(
        "/api/ambulances/emergency-requests",
        headers=p_headers,
        json={
            "pickup_lat": 12.9716,
            "pickup_lng": 77.5946,
            "emergency_type": "medical",
            "notes": "Test emergency",
            "consent_share_location": True,
        },
    )
    assert er.status_code == 201, er.text
    req_data = er.json()["request"]
    req_id = req_data["id"]
    assert req_data["status"] == "pending"
    assert req_data["confirmed_by_driver"] is False

    # Another unauthorized user cannot read this private emergency location
    vi_auth = _login(client, "blind@cityconnect.local", "User@1234")
    vi_headers = {"Authorization": f"Bearer {vi_auth['access_token']}"}
    priv_check = client.get(f"/api/ambulances/emergency-requests/{req_id}", headers=vi_headers)
    assert priv_check.status_code == 403

    # Admin assigns verified ambulance -> still confirmed_by_driver=False!
    adm_auth = _login(client, "admin@cityconnect.local", "Admin@1234")
    adm_headers = {"Authorization": f"Bearer {adm_auth['access_token']}"}
    ambs = client.get("/api/admin/ambulances", headers=adm_headers).json()
    assigned_amb = next(a for a in ambs if a["driver_id"] is not None)

    assign_resp = client.post(
        f"/api/admin/emergencies/{req_id}/assign",
        headers=adm_headers,
        json={"ambulance_id": assigned_amb["id"]},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["status"] == "assigned"
    assert assign_resp.json()["confirmed_by_driver"] is False

    # Ambulance driver accepts -> ONLY NOW confirmed_by_driver becomes True
    amb_drv_auth = _login(client, "ambdriver@cityconnect.local", "Driver@1234")
    amb_drv_headers = {"Authorization": f"Bearer {amb_drv_auth['access_token']}"}
    accept = client.post(
        f"/api/ambulances/driver/requests/{req_id}/action",
        headers=amb_drv_headers,
        json={"action": "accept"},
    )
    assert accept.status_code == 200
    assert accept.json()["confirmed_by_driver"] is True
    assert accept.json()["status"] == "on_the_way"

    # Complete lifecycle
    assert client.post(f"/api/ambulances/driver/requests/{req_id}/action", headers=amb_drv_headers, json={"action": "arrived"}).json()["status"] == "arrived"
    assert client.post(f"/api/ambulances/driver/requests/{req_id}/action", headers=amb_drv_headers, json={"action": "completed"}).json()["status"] == "completed"


def test_maps_services_chatbot_reports_and_websocket(client: TestClient):
    p_auth = _login(client, "passenger@cityconnect.local", "User@1234")
    p_headers = {"Authorization": f"Bearer {p_auth['access_token']}"}

    # City places, services, helplines, and walking route fallback
    assert len(client.get("/api/city/places").json()) >= 12
    assert len(client.get("/api/city/services").json()) >= 8
    helplines = client.get("/api/city/emergency-helplines").json()["helplines"]
    assert any(h["number"] == "112" for h in helplines)

    route = client.post(
        "/api/maps/route",
        json={"origin_lat": 12.9716, "origin_lng": 77.5946, "dest_lat": 12.9784, "dest_lng": 77.5695, "mode": "WALK", "language": "kn"},
    )
    assert route.status_code == 200
    assert route.json()["distance_km"] > 0

    # Chatbot saves session & history cleanly
    chat = client.post(
        "/api/chat/send",
        headers=p_headers,
        json={"message": "Where is the nearest hospital?", "language": "en", "latitude": 12.9716, "longitude": 77.5946},
    )
    assert chat.status_code == 200
    sess_id = chat.json()["session_id"]
    msgs = client.get(f"/api/chat/sessions/{sess_id}/messages", headers=p_headers).json()["messages"]
    assert len(msgs) == 2

    # Civic report upload validation: reject .exe, accept .png
    bad_rep = client.post(
        "/api/city/reports",
        headers=p_headers,
        data={"category": "Road Damage", "description": "Deep pothole near gate", "location_text": "MG Road"},
        files={"photo": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_rep.status_code == 400

    good_rep = client.post(
        "/api/city/reports",
        headers=p_headers,
        data={"category": "Road Damage", "description": "Deep pothole near gate", "location_text": "MG Road"},
        files={"photo": ("pothole.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert good_rep.status_code == 201
    rep_id = good_rep.json()["id"]

    # Admin updates report status
    adm_auth = _login(client, "admin@cityconnect.local", "Admin@1234")
    adm_headers = {"Authorization": f"Bearer {adm_auth['access_token']}"}
    upd = client.patch(f"/api/admin/reports/{rep_id}", headers=adm_headers, json={"status": "In Progress"})
    assert upd.status_code == 200
    assert upd.json()["status"] == "In Progress"

    # WebSocket authenticated connection
    with client.websocket_connect(f"/ws/live?token={p_auth['access_token']}") as ws:
        hello = ws.receive_json()
        assert hello["event"] == "connected"
        assert "buses" in hello["rooms"]


def test_person_stop_alert_system_deduplication_bus_mode_and_sms(client: TestClient):
    p_auth = _login(client, "passenger@cityconnect.local", "User@1234")
    p_headers = {"Authorization": f"Bearer {p_auth['access_token']}"}
    d_auth = _login(client, "busdriver@cityconnect.local", "Driver@1234")
    d_headers = {"Authorization": f"Bearer {d_auth['access_token']}"}

    routes = client.get("/api/buses/routes").json()
    route = routes[0]
    target_stop = route["stops"][1]  # Corporation Circle (12.9667, 77.5872)

    # 1. Must reject without explicit consent
    no_consent = client.post(
        "/api/stop-alerts/journeys",
        headers=p_headers,
        json={
            "mode": "bus_passenger",
            "destination_name": target_stop["name"],
            "dest_lat": target_stop["latitude"],
            "dest_lng": target_stop["longitude"],
            "route_id": route["id"],
            "stop_id": target_stop["id"],
            "consent_granted": False,
        },
    )
    assert no_consent.status_code == 400

    # 2. Start Bus Passenger Stop Alert journey with SMS consent (Twilio unconfigured -> honest status)
    start = client.post(
        "/api/stop-alerts/journeys",
        headers=p_headers,
        json={
            "mode": "bus_passenger",
            "destination_name": target_stop["name"],
            "dest_lat": target_stop["latitude"],
            "dest_lng": target_stop["longitude"],
            "route_id": route["id"],
            "stop_id": target_stop["id"],
            "thresholds_m": [1000, 500, 100],
            "consent_granted": True,
            "trusted_contact_sms_consent": True,
            "language": "en",
        },
    )
    assert start.status_code == 201, start.text
    journey_id = start.json()["journey"]["id"]
    sms_res = start.json()["start_sms_results"]
    assert len(sms_res) >= 1
    assert sms_res[0]["delivered"] is False
    assert sms_res[0]["status"] == "unconfigured"

    # 3. Push passenger GPS ~500m away (approx +0.0042 deg lat from target_stop) -> triggers 500m alert once
    near_500 = client.post(
        f"/api/stop-alerts/journeys/{journey_id}/location",
        headers=p_headers,
        json={"latitude": target_stop["latitude"] + 0.0042, "longitude": target_stop["longitude"]},
    )
    assert near_500.status_code == 200
    alerts_1 = near_500.json()["triggered_alerts"]
    assert len(alerts_1) == 1
    assert alerts_1[0]["stage"] == "passenger_500m"
    assert "500 meters away" in alerts_1[0]["spoken_text"]

    # Repeat GPS at ~480m -> MUST NOT duplicate 500m alert!
    near_480 = client.post(
        f"/api/stop-alerts/journeys/{journey_id}/location",
        headers=p_headers,
        json={"latitude": target_stop["latitude"] + 0.0040, "longitude": target_stop["longitude"]},
    )
    assert near_480.status_code == 200
    assert len(near_480.json()["triggered_alerts"]) == 0

    # 4. Verified Bus Driver starts GPS near target_stop -> triggers distinct bus_arrived_at_stop alert
    drv_start = client.post(
        "/api/tracking/start",
        headers=d_headers,
        json={"vehicle_type": "bus", "consent_granted": True},
    )
    assert drv_start.status_code == 201
    sess_id = drv_start.json()["session_id"]

    drv_loc = client.post(
        "/api/tracking/location",
        headers=d_headers,
        json={"session_id": sess_id, "latitude": target_stop["latitude"], "longitude": target_stop["longitude"]},
    )
    assert drv_loc.status_code == 200
    active_j = client.get("/api/stop-alerts/journeys/active", headers=p_headers).json()["journey"]
    assert "bus_arrived_at_stop" in active_j["triggered_stages"]
    assert "passenger_arrived" not in active_j["triggered_stages"]

    # 5. Passenger arrives at stop -> triggers passenger_arrived and completes journey
    arrived = client.post(
        f"/api/stop-alerts/journeys/{journey_id}/location",
        headers=p_headers,
        json={"latitude": target_stop["latitude"], "longitude": target_stop["longitude"]},
    )
    assert arrived.status_code == 200
    assert arrived.json()["journey"]["status"] == "arrived"
    assert any(a["stage"] == "passenger_arrived" for a in arrived.json()["triggered_alerts"])

    # Clean up driver tracking
    client.post(f"/api/tracking/stop/{sess_id}", headers=d_headers)

    # 6. Kannada blind mode journey + signal-lost alert check
    kn_start = client.post(
        "/api/stop-alerts/journeys",
        headers=p_headers,
        json={
            "mode": "blind_mode",
            "destination_name": target_stop["name"],
            "destination_name_kn": target_stop.get("name_kn"),
            "dest_lat": target_stop["latitude"],
            "dest_lng": target_stop["longitude"],
            "thresholds_m": [500],
            "consent_granted": True,
            "language": "kn",
        },
    )
    assert kn_start.status_code == 201
    kn_id = kn_start.json()["journey"]["id"]
    sig_lost = client.post(f"/api/stop-alerts/journeys/{kn_id}/signal-lost", headers=p_headers)
    assert sig_lost.status_code == 200
    assert sig_lost.json()["alert"]["stage"] == "signal_lost"
    kn_arr = client.post(
        f"/api/stop-alerts/journeys/{kn_id}/location",
        headers=p_headers,
        json={"latitude": target_stop["latitude"], "longitude": target_stop["longitude"]},
    )
    assert kn_arr.status_code == 200
    assert "ನೀವು ನಿಮ್ಮ ಗಮ್ಯಸ್ಥಾನ ತಲುಪಿದ್ದೀರಿ." in kn_arr.json()["triggered_alerts"][0]["spoken_text"]

    # 7. Verify configured defaults: First alert 500m, Voice Kannada+English (kn+en), Trusted SMS enabled
    defs = client.get("/api/stop-alerts/defaults").json()
    assert defs["first_alert_distance_m"] == 500
    assert defs["thresholds_m"] == [500, 100]
    assert defs["voice_language"] == "kn+en"
    assert defs["trusted_contact_sms_enabled"] is True

    default_j = client.post(
        "/api/stop-alerts/journeys",
        headers=p_headers,
        json={
            "mode": "bus_passenger",
            "destination_name": target_stop["name"],
            "destination_name_kn": target_stop.get("name_kn"),
            "dest_lat": target_stop["latitude"],
            "dest_lng": target_stop["longitude"],
            "route_id": route["id"],
            "stop_id": target_stop["id"],
            "consent_granted": True,
        },
    )
    assert default_j.status_code == 201, default_j.text
    dj = default_j.json()["journey"]
    assert dj["thresholds_m"] == [500, 100]
    assert dj["language"] == "kn+en"
    assert dj["trusted_contact_sms_consent"] is True
    assert default_j.json()["start_sms_results"][0]["status"] == "unconfigured"

    # Trigger 500m bilingual alert and verify both kn-IN and en-IN spoken_parts
    bi_500 = client.post(
        f"/api/stop-alerts/journeys/{dj['id']}/location",
        headers=p_headers,
        json={"latitude": target_stop["latitude"] + 0.0042, "longitude": target_stop["longitude"]},
    )
    assert bi_500.status_code == 200
    bi_alert = bi_500.json()["triggered_alerts"][0]
    assert bi_alert["stage"] == "passenger_500m"
    langs = [p["lang"] for p in bi_alert["spoken_parts"]]
    assert langs == ["kn-IN", "en-IN"]
    assert "500 ಮೀಟರ್" in bi_alert["spoken_parts"][0]["text"]
    assert "500 meters away" in bi_alert["spoken_parts"][1]["text"]
