window.CC.initAppShell("dashboard", "Smart City Dashboard");

const user = window.CC.getUser();
if (user) {
  document.getElementById("welcomeTitle").textContent = `Welcome, ${user.full_name}`;
}

const mapCtrl = new window.CCMap.SmartMapController("dashMap", "dashMapStatus");
let userCoords = window.CCMap.getCachedGPS();

async function loadDashboardData() {
  try {
    const [buses, ambulances, places] = await Promise.all([
      window.CC.apiFetch("/api/buses/live"),
      window.CC.apiFetch("/api/ambulances/available"),
      window.CC.apiFetch("/api/city/places"),
    ]);

    const liveBuses = buses.filter((b) => b.has_live_gps);
    document.getElementById("statLiveBuses").textContent = String(liveBuses.length);
    document.getElementById("statAmbReady").textContent = String(
      ambulances.filter((a) => a.availability_status === "available").length
    );
    document.getElementById("statPlaces").textContent = String(places.length);

    liveBuses.forEach((b) => {
      mapCtrl.upsertMarker(`bus-${b.id}`, b.latitude, b.longitude, {
        title: `Bus ${b.bus_number}`,
        color: "#38bdf8",
        popupHtml: `<strong>Bus ${window.CC.escapeHtml(b.bus_number)}</strong><br>${window.CC.escapeHtml(b.route ? b.route.name : "")}<br>Status: ${window.CC.escapeHtml(b.operating_status)}`,
      });
    });

    places.slice(0, 12).forEach((p) => {
      const isHosp = p.category === "Hospitals";
      mapCtrl.upsertMarker(`place-${p.id}`, p.latitude, p.longitude, {
        title: p.name,
        color: isHosp ? "#ef4444" : "#8b5cf6",
        popupHtml: `<strong>${window.CC.escapeHtml(p.name)}</strong><br>${window.CC.escapeHtml(p.category)}<br>${window.CC.escapeHtml(p.address)}`,
      });
    });
  } catch (err) {
    window.CC.showToast("Dashboard load notice", err.message);
  }

  if (window.CC.getToken()) {
    try {
      const [notifs, chats] = await Promise.all([
        window.CC.apiFetch("/api/auth/notifications"),
        window.CC.apiFetch("/api/chat/sessions"),
      ]);
      const box = document.getElementById("dashNotifications");
      const items = [];
      notifs.slice(0, 3).forEach((n) => {
        items.push(`<div style="padding:8px 0; border-bottom:1px solid var(--border)"><strong>${window.CC.escapeHtml(n.title)}</strong><div class="muted">${window.CC.escapeHtml(n.message)}</div></div>`);
      });
      chats.slice(0, 2).forEach((c) => {
        items.push(`<div style="padding:8px 0; border-bottom:1px solid var(--border)">💬 <a href="/chatbot.html?session=${c.id}" style="color:var(--primary)">${window.CC.escapeHtml(c.title)}</a></div>`);
      });
      box.innerHTML = items.length ? items.join("") : "No notifications or recent conversations yet.";
    } catch {
      // ignore
    }
  }
}

async function refreshLocationWidgets(coords) {
  if (!coords) return;
  document.getElementById("gpsStatusBadge").textContent = "GPS Active";
  document.getElementById("gpsStatusBadge").className = "badge badge-success";
  document.getElementById("dashGpsCoords").textContent = `GPS: ${coords.lat.toFixed(5)}, ${coords.lng.toFixed(5)} (±${Math.round(coords.accuracy || 0)}m)`;
  mapCtrl.upsertMarker("me", coords.lat, coords.lng, { title: "Your GPS Location", color: "#10b981", popupHtml: "<strong>Your Location</strong>" });
  mapCtrl.setCenter(coords.lat, coords.lng, 13);

  try {
    const [stops, hospRes] = await Promise.all([
      window.CC.apiFetch(`/api/buses/stops/nearby?lat=${coords.lat}&lng=${coords.lng}&radius_km=15`),
      window.CC.apiFetch(`/api/maps/nearby?lat=${coords.lat}&lng=${coords.lng}&category=hospital`),
    ]);
    const stopsEl = document.getElementById("dashNearbyStops");
    stopsEl.innerHTML = stops.slice(0, 4).map((s) =>
      `<div style="padding:6px 0; border-bottom:1px solid var(--border)">
        <strong>${window.CC.escapeHtml(s.name)}</strong> <span class="badge">${s.distance_km} km</span><br>
        <span class="muted">Route ${window.CC.escapeHtml(s.route_code || "")} • ~${s.walk_eta_min} min walk</span>
      </div>`
    ).join("") || "No bus stops found within 15 km.";

    const hospEl = document.getElementById("dashNearbyHospitals");
    hospEl.innerHTML = (hospRes.places || []).slice(0, 4).map((h) =>
      `<div style="padding:6px 0; border-bottom:1px solid var(--border)">
        <strong>${window.CC.escapeHtml(h.name)}</strong> <span class="badge">${h.distance_km} km</span><br>
        <a href="${h.directions_url}" target="_blank" rel="noopener" style="color:var(--primary); font-size:0.84rem;">Directions →</a>
      </div>`
    ).join("") || "No hospitals found nearby.";
  } catch (err) {
    window.CC.showToast("Location query error", err.message);
  }
}

document.getElementById("detectGpsBtn").onclick = async () => {
  try {
    userCoords = await window.CCMap.requestUserGPS();
    await refreshLocationWidgets(userCoords);
  } catch (err) {
    window.CC.showToast("GPS Unavailable", err.message);
  }
};

document.getElementById("quickChatForm").onsubmit = async (e) => {
  e.preventDefault();
  const ansEl = document.getElementById("quickChatAnswer");
  if (!window.CC.getToken()) {
    ansEl.style.display = "block";
    ansEl.textContent = "Please sign in first to save and run AI City Assistant queries.";
    return;
  }
  const msg = document.getElementById("quickChatInput").value.trim();
  ansEl.style.display = "block";
  ansEl.textContent = "Asking CityConnect AI...";
  try {
    const res = await window.CC.apiFetch("/api/chat/send", {
      method: "POST",
      body: JSON.stringify({
        message: msg,
        language: localStorage.getItem("cc_lang") || "en",
        latitude: userCoords ? userCoords.lat : null,
        longitude: userCoords ? userCoords.lng : null,
      }),
    });
    ansEl.textContent = res.assistant_message.content;
  } catch (err) {
    ansEl.textContent = `Error: ${err.message}`;
  }
};

window.addEventListener("cc:ws-message", (e) => {
  const msg = e.detail;
  if (msg && msg.event === "bus_location") {
    mapCtrl.upsertMarker(`bus-${msg.bus_id}`, msg.latitude, msg.longitude, {
      title: `Bus ${msg.bus_number}`,
      color: "#38bdf8",
      popupHtml: `<strong>Bus ${window.CC.escapeHtml(msg.bus_number)}</strong><br>Speed: ${msg.speed_kmh || 0} km/h`,
    });
  }
});

(async () => {
  await mapCtrl.init(userCoords?.lat, userCoords?.lng, 12);
  await loadDashboardData();
  if (userCoords) await refreshLocationWidgets(userCoords);
})();
