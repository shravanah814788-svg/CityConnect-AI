window.CC.initAppShell("driver-dashboard", "Driver Operations Dashboard");

const user = window.CC.getUser();
let watchId = null;
let activeSessionId = null;

function showWarning(msg) {
  const el = document.getElementById("driverAuthWarning");
  el.textContent = msg;
  el.style.display = "block";
}

async function initDriverConsole() {
  if (!window.CC.getToken() || !user) {
    showWarning("Please sign in with a Bus Driver or Ambulance Driver account to use the Driver Dashboard.");
    document.getElementById("driverControlsCard").style.display = "none";
    return;
  }
  if (user.role !== "bus_driver" && user.role !== "ambulance_driver") {
    showWarning(`Current role is '${user.role}'. Sign in as a Bus Driver or Ambulance Driver to broadcast vehicle GPS.`);
    document.getElementById("driverControlsCard").style.display = "none";
    return;
  }

  const drv = user.driver;
  document.getElementById("driverVerificationStatus").textContent = drv && drv.is_verified
    ? `Verified ${drv.driver_type.toUpperCase()} Driver • License: ${drv.license_number}`
    : "Pending Administrator Verification (GPS broadcast disabled until verified)";

  if (!drv || !drv.is_verified) {
    document.getElementById("startDriverGpsBtn").disabled = true;
  }

  if (user.role === "bus_driver") {
    document.getElementById("busDriverPanel").style.display = "grid";
    await loadBusDriverData();
  } else {
    document.getElementById("ambDriverPanel").style.display = "grid";
    await loadAmbDriverData();
  }
}

async function loadBusDriverData() {
  try {
    const data = await window.CC.apiFetch("/api/buses/driver/assigned");
    if (!data.assigned) {
      document.getElementById("assignedBusDetails").textContent = "No bus has been assigned to your driver profile by an Admin yet.";
      return;
    }
    const b = data.bus;
    document.getElementById("assignedBusDetails").innerHTML = `
      <strong>${window.CC.escapeHtml(b.bus_number)}</strong> (${window.CC.escapeHtml(b.registration_number)})<br>
      Capacity: ${b.capacity} • Tracking: <strong>${b.is_tracking_active ? "LIVE" : "Offline"}</strong>
    `;
    document.getElementById("drvBusOpStatus").value = b.operating_status;
    document.getElementById("drvBusAvail").value = b.availability;

    const r = data.route_detail;
    document.getElementById("assignedRouteStops").innerHTML = r
      ? `<strong>${window.CC.escapeHtml(r.route_code)} — ${window.CC.escapeHtml(r.name)}</strong><br>
         ${r.stops.map((s) => `<div style="padding:6px 0; border-bottom:1px solid var(--border)">#${s.stop_order} ${window.CC.escapeHtml(s.name)}</div>`).join("")}`
      : "No route linked to this bus yet.";
  } catch (err) {
    showWarning(err.message);
  }
}

async function loadAmbDriverData() {
  try {
    const data = await window.CC.apiFetch("/api/ambulances/driver/queue");
    const amb = data.ambulance;
    document.getElementById("assignedAmbDetails").innerHTML = amb
      ? `<strong>${window.CC.escapeHtml(amb.vehicle_number)}</strong> (${window.CC.escapeHtml(amb.vehicle_type)})<br>
         Provider: ${window.CC.escapeHtml(amb.provider_name)}<br>
         Status: <span class="badge">${window.CC.escapeHtml(amb.availability_status)}</span>`
      : "No ambulance unit assigned by Admin yet.";

    const listEl = document.getElementById("ambDriverRequestsList");
    const reqs = data.requests || [];
    if (!reqs.length) {
      listEl.innerHTML = `<div class="muted">No active or pending emergency requests right now.</div>`;
      return;
    }
    listEl.innerHTML = reqs.map((r) => `
      <div class="stat-card" style="padding:14px;">
        <div style="display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px;">
          <strong>Emergency #${r.id} — ${window.CC.escapeHtml(r.emergency_type)}</strong>
          <span class="badge ${r.confirmed_by_driver ? "badge-success" : "badge-warning"}">${window.CC.escapeHtml(r.status)}</span>
        </div>
        <div class="muted">${window.CC.escapeHtml(r.notes || "No extra notes")}</div>
        <div class="muted" style="font-size:0.84rem;">Patient Pickup: ${r.pickup_lat.toFixed(5)}, ${r.pickup_lng.toFixed(5)}</div>
        <div style="display:flex; gap:8px; flex-wrap:wrap; margin-top:8px;">
          <a href="https://www.google.com/maps/dir/?api=1&destination=${r.pickup_lat},${r.pickup_lng}&travelmode=driving" target="_blank" rel="noopener" class="btn btn-sm">🧭 Navigate to Patient</a>
          ${!r.confirmed_by_driver && (r.status === "pending" || r.status === "assigned") ? `
            <button class="btn btn-sm btn-success" onclick="driverAmbAction(${r.id}, 'accept')">✓ Accept &amp; Dispatch</button>
            <button class="btn btn-sm btn-danger" onclick="driverAmbAction(${r.id}, 'reject')">✕ Reject</button>
          ` : ""}
          ${r.confirmed_by_driver && r.status === "on_the_way" ? `<button class="btn btn-sm btn-primary" onclick="driverAmbAction(${r.id}, 'arrived')">Mark Arrived</button>` : ""}
          ${r.confirmed_by_driver && r.status === "arrived" ? `<button class="btn btn-sm btn-success" onclick="driverAmbAction(${r.id}, 'completed')">Mark Completed</button>` : ""}
        </div>
      </div>
    `).join("");
  } catch (err) {
    showWarning(err.message);
  }
}

window.driverAmbAction = async function (reqId, action) {
  try {
    await window.CC.apiFetch(`/api/ambulances/driver/requests/${reqId}/action`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    window.CC.showToast("Emergency Updated", `Request #${reqId}: ${action}`);
    await loadAmbDriverData();
  } catch (err) {
    window.CC.showToast("Action Failed", err.message);
  }
};

document.getElementById("busStatusForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await window.CC.apiFetch("/api/buses/driver/status", {
      method: "PATCH",
      body: JSON.stringify({
        operating_status: document.getElementById("drvBusOpStatus").value,
        availability: document.getElementById("drvBusAvail").value,
      }),
    });
    window.CC.showToast("Bus Status Updated", "Passengers can now see your updated operating status.");
    await loadBusDriverData();
  } catch (err) {
    window.CC.showToast("Update Failed", err.message);
  }
};

document.getElementById("startDriverGpsBtn").onclick = async () => {
  if (!navigator.geolocation) {
    window.CC.showToast("Error", "Geolocation is not supported in this browser.");
    return;
  }
  const vType = user.role === "bus_driver" ? "bus" : "ambulance";
  try {
    const startRes = await window.CC.apiFetch("/api/tracking/start", {
      method: "POST",
      body: JSON.stringify({
        vehicle_type: vType,
        consent_granted: true,
        consent_text: `Authorized ${vType} driver explicitly started live shift GPS sharing.`,
      }),
    });
    activeSessionId = startRes.session_id;
    localStorage.setItem("cc_active_tracking_session", JSON.stringify({ session_id: activeSessionId, vehicle_type: vType }));
    window.CC.renderTrackingBanner();
    document.getElementById("startDriverGpsBtn").disabled = true;
    document.getElementById("stopDriverGpsBtn").disabled = false;

    watchId = navigator.geolocation.watchPosition(
      async (pos) => {
        if (!activeSessionId) return;
        const { latitude, longitude, accuracy, speed, heading } = pos.coords;
        document.getElementById("driverLastCoords").textContent =
          `Transmitting live GPS: ${latitude.toFixed(5)}, ${longitude.toFixed(5)} (±${Math.round(accuracy || 0)}m)`;
        try {
          await window.CC.apiFetch("/api/tracking/location", {
            method: "POST",
            body: JSON.stringify({
              session_id: activeSessionId,
              latitude,
              longitude,
              accuracy_m: accuracy,
              speed_mps: speed,
              heading,
            }),
          });
        } catch {}
      },
      (err) => {
        document.getElementById("driverLastCoords").textContent = `GPS Error: ${err.message}`;
      },
      { enableHighAccuracy: true, maximumAge: 3000, timeout: 10000 }
    );
    window.CC.showToast("Live GPS Active", "Authorized vehicle telemetry is now streaming.");
  } catch (err) {
    window.CC.showToast("Could Not Start Tracking", err.message);
  }
};

async function stopDriverTracking() {
  if (watchId != null && navigator.geolocation) {
    navigator.geolocation.clearWatch(watchId);
    watchId = null;
  }
  if (activeSessionId) {
    try { await window.CC.apiFetch(`/api/tracking/stop/${activeSessionId}`, { method: "POST" }); } catch {}
    activeSessionId = null;
  }
  localStorage.removeItem("cc_active_tracking_session");
  window.CC.renderTrackingBanner();
  document.getElementById("startDriverGpsBtn").disabled = false;
  document.getElementById("stopDriverGpsBtn").disabled = true;
  document.getElementById("driverLastCoords").textContent = "GPS sharing stopped.";
}

document.getElementById("stopDriverGpsBtn").onclick = stopDriverTracking;
window.addEventListener("cc:tracking-stopped", stopDriverTracking);
document.getElementById("refreshAmbQueueBtn").onclick = loadAmbDriverData;

window.addEventListener("cc:ws-message", (e) => {
  if (user && user.role === "ambulance_driver" && (e.detail?.event === "emergency_created" || e.detail?.event === "emergency_updated")) {
    loadAmbDriverData();
  }
});

initDriverConsole();
