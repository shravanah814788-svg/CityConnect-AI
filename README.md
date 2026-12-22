# CityConnect AI — Smart Mobility, Emergency & Blind Assistance Platform

**Tagline:** *"Your Smart City. Your AI Assistant."*

CityConnect AI is a full-stack Smart City platform built with **FastAPI**, **SQLAlchemy (SQLite)**, **WebSockets**, **Google Gemini AI (`google-genai`)**, **Google Maps Platform (with OpenStreetMap/Leaflet fallback)**, and a responsive **HTML5 / CSS3 / JavaScript** glassmorphic UI.

---

## Folder Structure

```text
CityConnect AI/
├── backend/
│   ├── main.py                  # FastAPI app, WebSocket endpoint, rate limiting, static serving
│   ├── config.py                # Environment settings (no hardcoded keys)
│   ├── database.py              # SQLAlchemy engine & SQLite session setup
│   ├── models.py                # 19 relational tables (Users, Drivers, Buses, Routes, Stops, Ambulances, etc.)
│   ├── schemas.py               # Pydantic v2 input/output validation schemas
│   ├── auth.py                  # Bcrypt password hashing, JWT tokens, RBAC & audit logger
│   ├── chatbot.py               # Gemini AI assistant grounded in real DB + Google Places
│   ├── maps_service.py          # Backend proxy for Google Places, Routes & Geocoding APIs
│   ├── websocket_manager.py     # Room-scoped real-time WebSocket broadcaster
│   ├── seed.py                  # Reference routes/services/places + optional demo test accounts
│   └── routes/                  # auth, buses, ambulances, tracking, maps, chatbot, city, admin
├── frontend/
│   ├── index.html               # Landing Page
│   ├── login.html               # Login
│   ├── register.html            # Multi-role Registration
│   ├── dashboard.html           # Smart City Dashboard
│   ├── bus-tracking.html        # Live Bus Tracking
│   ├── ambulance-tracking.html  # Live Ambulance Tracking
│   ├── emergency-sos.html       # One-Touch Emergency SOS
│   ├── blind-assistance.html    # Voice-First Blind Assistance (EN & ಕನ್ನಡ)
│   ├── voice-navigation.html    # Turn-by-Turn Spoken Walking Navigation
│   ├── nearby-hospitals.html    # Nearby Hospitals & City Places
│   ├── chatbot.html             # AI City Assistant
│   ├── driver-dashboard.html    # Bus & Ambulance Driver Console
│   ├── admin-dashboard.html     # Admin Control Center
│   ├── profile.html             # Profile & Trusted Contacts
│   ├── settings.html            # Theme, Language & Accessibility Settings
│   ├── services.html            # Verified Government Service Portals
│   ├── reports.html             # Civic Problem Reporting & Tracking
│   └── assets/                  # Glassmorphic CSS, i18n, core shell, map-bridge, voice-engine, page controllers
├── database/                    # SQLite database directory
├── uploads/                     # Validated civic report photo uploads
├── tests/
│   └── test_cityconnect.py      # End-to-end automated pytest suite
├── .env.example
├── requirements.txt
└── README.md
```

---

## Required API Keys & Google Cloud Setup

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Configure these keys inside `.env`:

1. **`SECRET_KEY`**: Strong random secret string used to sign JWT tokens.
2. **`GEMINI_API_KEY`**: Obtain from Google AI Studio (`https://aistudio.google.com/apikey`). Used strictly on the backend (`backend/chatbot.py`) with `GEMINI_MODEL=gemini-4-hydrogen`.
3. **`GOOGLE_MAPS_SERVER_API_KEY`**:
   - In Google Cloud Console, enable billing for your project.
   - Enable **Places API (New)**, **Routes API**, and **Geocoding API**.
   - Create an API key restricted by **IP address** (your server IP) and restricted to only those three APIs.
4. **`GOOGLE_MAPS_BROWSER_KEY`**:
   - Enable **Maps JavaScript API**.
   - Create a **separate** API key restricted by **HTTP referrers** (e.g., `http://127.0.0.1:8000/*`, `http://localhost:8000/*`) and restricted exclusively to **Maps JavaScript API**.
   - If left blank, CityConnect AI transparently falls back to **OpenStreetMap + Leaflet.js** for map rendering and Haversine estimates for routing while clearly indicating that Google Maps is not configured.

---

## Database Setup & Seeding (Windows PowerShell)

1. Activate the virtual environment and install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Initialize the SQLite database (`database/cityconnect.db`) and seed reference routes, verified government portals, city places, **and sample test accounts**:
   ```powershell
   .\.venv\Scripts\python.exe -m backend.seed
   ```
   Sample test accounts created by `backend/seed.py`:
   - **Admin:** `admin@cityconnect.local` / `Admin@1234`
   - **Passenger:** `passenger@cityconnect.local` / `User@1234`
   - **Visually Impaired User:** `blind@cityconnect.local` / `User@1234`
   - **Bus Driver (Verified):** `busdriver@cityconnect.local` / `Driver@1234`
   - **Ambulance Driver (Verified):** `ambdriver@cityconnect.local` / `Driver@1234`

---

## Running Backend & Frontend (Windows PowerShell)

FastAPI serves both the REST/WebSocket backend and all frontend HTML/CSS/JS pages on a single port:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Open in browser:
- Landing Page: `http://127.0.0.1:8000/`
- Smart City Dashboard: `http://127.0.0.1:8000/dashboard.html`
- API Interactive Docs: `http://127.0.0.1:8000/docs`

---

## Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## How to Test Each Core Module Manually

### 1. Live Bus Tracking
1. Open **Browser Window A** (or Incognito), go to `http://127.0.0.1:8000/login.html`, and sign in as `busdriver@cityconnect.local`.
2. On **Driver Dashboard**, click **Start Opt-In GPS Sharing** and allow browser location permission. Notice the visible green tracking banner at the top of the screen.
3. Open **Browser Window B**, sign in as `passenger@cityconnect.local`, go to **Live Bus Tracking** (`/bus-tracking.html`), and watch the live bus marker, speed, distance, and ETA update in real time over WebSocket.
4. Save route `335-E` as a Favourite Route; when the driver's live GPS enters within 800m of the saved stop, an approaching-bus notification is generated.

### 2. Live Ambulance Tracking (Verified Dispatch Only)
1. Sign in as `passenger@cityconnect.local` and go to **Live Ambulance Tracking** (`/ambulance-tracking.html`).
2. Detect GPS (or lookup an address) and submit an ambulance request. Notice it strictly displays **Awaiting Authorized Driver Confirmation** (never falsely claiming dispatch).
3. In another session, sign in as `admin@cityconnect.local` on `/admin-dashboard.html` to assign a verified ambulance, OR sign in directly as `ambdriver@cityconnect.local` on `/driver-dashboard.html`.
4. Click **Accept & Dispatch** as the verified Ambulance Driver and start GPS sharing. The passenger's screen updates via WebSocket to **Confirmed by Verified Ambulance Driver** and shows live ambulance movement and ETA.

### 3. Blind Assistance & Voice Navigation
1. Open `/blind-assistance.html` or `/voice-navigation.html` (works best in Chrome/Edge with microphone + speaker enabled).
2. Test **High Contrast Mode**, **Large Text**, and **EN / ಕನ್ನಡ** language switching.
3. Click **Speak Command** (or type `"Where am I?"`, `"Find the nearest bus stop"`, `"Find the nearest hospital"`, `"Take me to KSR Bengaluru Railway Station"`).
4. Verify spoken turn-by-turn output, GPS loss announcements, and the prominent safety warning regarding physical obstacles and traffic signals.

### 4. Person Stop Alert System (Web & Android)
- **Web Interface (`/stop-alerts.html`):** Choose **Destination Alert**, **Bus Passenger Mode**, or **Blind Person Stop Mode**, pick a bus route/stop or search a destination, configure thresholds (`1000 m`, `500 m`, `100 m`), grant GPS consent, and monitor real-time English/ಕನ್ನಡ voice announcements, desktop notifications, and optional Twilio SMS delivery logs.
- **Android Expo App (`android-app/`):**
  ```powershell
  cd android-app
  Copy-Item .env.example .env
  npm install
  npm run typecheck
  npx expo start --android
  ```
  - For real background notification & GPS testing on a physical Android phone:
    1. Set `EXPO_PUBLIC_API_URL=http://<YOUR_LAN_IP>:8000` in `android-app/.env` and start FastAPI with `--host 0.0.0.0 --port 8000`.
    2. Use an Android development build (`npx expo run:android` or EAS build) rather than Expo Go for full `ACCESS_BACKGROUND_LOCATION` foreground-service testing, and grant **"Allow all the time"** location access + notification permission when prompted.
    3. Start a Stop Alert journey, lock/minimize the screen, and approach or simulate movement toward the selected stop to verify foreground-service notifications, Android TTS (`expo-speech`), and offline fallback alerts.

---

## External Services & Hardware Dependencies
- **Google Gemini AI**: Natural-language multi-turn responses require a valid `GEMINI_API_KEY`.
- **Google Maps Platform**: Live Google Places search, street-level walking/driving turn-by-turn Routes API, and Geocoding require `GOOGLE_MAPS_SERVER_API_KEY` (and `GOOGLE_MAPS_BROWSER_KEY` for Google Maps JS rendering, plus `EXPO_PUBLIC_GOOGLE_MAPS_ANDROID_KEY` for Android).
- **Optional Twilio SMS (`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`)**: Trusted-contact journey SMS messages are only sent when real Twilio credentials are set; otherwise delivery logs honestly show `unconfigured`.
- **Official Transit / EMS Integrations**: Real city-wide bus and ambulance feeds require onboard GPS hardware or municipal GTFS-RT / CAD APIs; civic reports are managed within CityConnect unless integrated with a municipal grievance API.
- **Physical Obstacle Detection**: Standard browser/phone GPS cannot detect potholes, curbs, moving traffic, or signals—ultrasonic/LiDAR hardware or computer-vision wearables would be required for obstacle sensing.
