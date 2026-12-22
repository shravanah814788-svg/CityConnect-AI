window.CC.initAppShell("ambulance-tracking", "Live Ambulance Tracking");

const mapCtrl = new window.CCMap.SmartMapController("ambMap", "ambMapStatus");
let userCoords = window.CCMap.getCachedGPS();
let activeRequestId = null;

function setPickupCoords(lat, lng, addr = "") {
  document.getElementById("pickupLat").value = lat.toFixed(6);
  document.getElementById("pickupLng").value = lng.toFixed(6);
  if (addr) document.getElementById("manualAddressInput").value = addr;
  mapCtrl.upsertMarker("pickup", lat, lng, { title: "Pickup Location", color: "#ef4444", popupHtml: "<strong>Emergency Pickup</strong>" });
  mapCtrl.setCenter(lat, lng, 14);
}

async function loadAvailableAmbulances() {
  const q = userCoords ? `?lat=${userCoords.lat}&lng=${userCoords.lng}` : "";
  const list = await window.CC.apiFetch(`/api/ambulances/available${q}`);
  const select = document.getElementById("preferredAmbSelect");
  const currentVal = select.value;
  select.innerHTML = `<option value="">Any available verified ambulance</option>` +
    list.map((a) => `<option value="${a.id}">${window.CC.escapeHtml(a.vehicle_number)} (${window.CC.escapeHtml(a.vehicle_type)}) — ${window.CC.escapeHtml(a.availability_status)}</option>`).join("");
  select.value = currentVal;

  const box = document.getElementById("availableAmbList");
  box.innerHTML = list.map((a) => `
    <div class="stat-card" style="padding:12px;">
      <div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap;">
        <strong>${window.CC.escapeHtml(a.vehicle_number)} (${window.CC.escapeHtml(a.vehicle_type)})</strong>
        <span class="badge ${a.availability_status === "available" ? "badge-success" : "badge-warning"}">${window.CC.escapeHtml(a.availability_status)}</span>
      </div>
      <div class="muted">${window.CC.escapeHtml(a.provider_name)} • Verified: ${a.is_verified ? "Yes" : "No"}</div>
      <div class="muted" style="font-size:0.84rem;">${a.has_live_gps ? `GPS Active${a.distance_km != null ? ` • ${a.distance_km} km (~${a.eta_minutes} min)` : ""}` : "GPS Standby (On-duty location shared upon active dispatch)"}</div>
    </div>
  `).join("") || `<div class="muted">No verified ambulances registered. Call 108 / 112.</div>`;
}

async function loadMyRequests() {
  if (!window.CC.getToken()) return;
  try {
    const reqs = await window.CC.apiFetch("/api/ambulances/emergency-requests/my");
    const box = document.getElementById("myEmergenciesList");
    if (!reqs.length) {
      box.textContent = "No emergency requests submitted yet.";
      return;
    }

    const latestActive = reqs.find((r) => !["completed", "cancelled", "rejected"].includes(r.status));
    if (latestActive) {
      activeRequestId = latestActive.id;
      window.CC.sendWsAction({ action: "subscribe_emergency", emergency_request_id: latestActive.id });
      const badge = document.getElementById("ambConfirmBadge");
      badge.textContent = latestActive.confirmed_by_driver ? `Confirmed: ${latestActive.status}` : "Pending Driver Confirmation";
      badge.className = `badge ${latestActive.confirmed_by_driver ? "badge-success" : "badge-warning"}`;

      if (latestActive.confirmed_by_driver && latestActive.ambulance && latestActive.ambulance.has_live_gps) {
        mapCtrl.upsertMarker("confirmed-amb", latestActive.ambulance.latitude, latestActive.ambulance.longitude, {
          title: `Ambulance ${latestActive.ambulance.vehicle_number}`,
          color: "#10b981",
          popupHtml: `<strong>Confirmed Ambulance ${window.CC.escapeHtml(latestActive.ambulance.vehicle_number)}</strong>`,
        });
        document.getElementById("ambEtaInfo").textContent =
          latestActive.eta_minutes ? `Confirmed ETA: ~${latestActive.eta_minutes} min (${latestActive.distance_km} km)` : "Confirmed — Waiting for ambulance GPS update";
      } else {
        document.getElementById("ambEtaInfo").textContent = "Waiting for verified ambulance driver acceptance";
      }
    }

    box.innerHTML = reqs.map((r) => `
      <div class="stat-card" style="padding:14px; margin-bottom:10px;">
        <div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <strong>Request #${r.id} — ${window.CC.escapeHtml(r.emergency_type)}</strong>
          <span class="badge ${r.confirmed_by_driver ? "badge-success" : "badge-warning"}">${window.CC.escapeHtml(r.status.replace("_", " "))}</span>
        </div>
        <div style="font-size:0.88rem; margin-top:4px;">${window.CC.escapeHtml(r.dispatch_confirmation_label)}</div>
        ${r.ambulance ? `<div class="muted">Unit: ${window.CC.escapeHtml(r.ambulance.vehicle_number)} (${window.CC.escapeHtml(r.ambulance.provider_name)})</div>` : ""}
        <div class="muted" style="font-size:0.82rem;">Pickup: ${r.pickup_lat.toFixed(4)}, ${r.pickup_lng.toFixed(4)} (${r.location_source})</div>
        ${!["completed", "cancelled"].includes(r.status) ? `<div style="margin-top:8px;"><button class="btn btn-sm" onclick="cancelEmergency(${r.id})">Cancel Request</button></div>` : ""}
      </div>
    `).join("");
  } catch (err) {
    window.CC.showToast("Error loading requests", err.message);
  }
}

window.cancelEmergency = async function (reqId) {
  try {
    await window.CC.apiFetch(`/api/ambulances/emergency-requests/${reqId}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason: "Cancelled by citizen" }),
    });
    window.CC.showToast("Request Cancelled", `Emergency #${reqId} was cancelled.`);
    await loadMyRequests();
  } catch (err) {
    window.CC.showToast("Cancel Failed", err.message);
  }
};

document.getElementById("ambDetectGpsBtn").onclick = async () => {
  try {
    userCoords = await window.CCMap.requestUserGPS();
    setPickupCoords(userCoords.lat, userCoords.lng);
    await loadAvailableAmbulances();
  } catch (err) {
    window.CC.showToast("GPS Error", err.message);
  }
};

document.getElementById("geocodeBtn").onclick = async () => {
  const q = document.getElementById("manualAddressInput").value.trim();
  if (!q) return;
  try {
    const res = await window.CC.apiFetch(`/api/maps/geocode?q=${encodeURIComponent(q)}`);
    if (res.results && res.results.length) {
      const first = res.results[0];
      setPickupCoords(first.latitude, first.longitude, first.formatted_address);
    } else {
      window.CC.showToast("Location Not Found", res.notice || "Try a nearby landmark or enter GPS coordinates.");
    }
  } catch (err) {
    window.CC.showToast("Lookup Failed", err.message);
  }
};

document.getElementById("ambRequestForm").onsubmit = async (e) => {
  e.preventDefault();
  if (!window.CC.getToken()) {
    location.href = "/login.html";
    return;
  }
  const btn = document.getElementById("submitAmbBtn");
  btn.disabled = true;
  try {
    const lat = parseFloat(document.getElementById("pickupLat").value);
    const lng = parseFloat(document.getElementById("pickupLng").value);
    const prefAmb = document.getElementById("preferredAmbSelect").value;
    const res = await window.CC.apiFetch("/api/ambulances/emergency-requests", {
      method: "POST",
      body: JSON.stringify({
        pickup_lat: lat,
        pickup_lng: lng,
        pickup_address: document.getElementById("manualAddressInput").value.trim() || null,
        location_source: userCoords ? "gps" : "manual",
        emergency_type: document.getElementById("emergencyType").value,
        notes: document.getElementById("ambNotes").value.trim() || null,
        preferred_ambulance_id: prefAmb ? parseInt(prefAmb, 10) : null,
        consent_share_location: document.getElementById("ambConsentCheck").checked,
        notify_trusted_contacts: true,
      }),
    });
    window.CC.showToast("Request Submitted (Pending Verification)", `Request #${res.request.id} sent to verified dispatchers & drivers.`);
    await loadMyRequests();
  } catch (err) {
    window.CC.showToast("Request Error", err.message);
  } finally {
    btn.disabled = false;
  }
};

document.getElementById("refreshMyReqsBtn").onclick = loadMyRequests;

window.addEventListener("cc:ws-message", (e) => {
  const msg = e.detail;
  if (!msg) return;
  if (msg.event === "emergency_updated") {
    loadMyRequests();
  } else if (msg.event === "ambulance_location" && activeRequestId) {
    mapCtrl.upsertMarker("confirmed-amb", msg.latitude, msg.longitude, {
      title: `Ambulance ${msg.vehicle_number}`,
      color: "#10b981",
      popupHtml: `<strong>Confirmed Ambulance ${window.CC.escapeHtml(msg.vehicle_number)}</strong>`,
    });
    loadMyRequests();
  }
});

(async () => {
  await mapCtrl.init(userCoords?.lat, userCoords?.lng, 13);
  if (userCoords) setPickupCoords(userCoords.lat, userCoords.lng);
  await Promise.all([loadAvailableAmbulances(), loadMyRequests()]);
})();
