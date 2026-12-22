window.CC.initAppShell("bus-tracking", "Live Bus Tracking");

const mapCtrl = new window.CCMap.SmartMapController("busMap", "busMapStatus");
let userCoords = window.CCMap.getCachedGPS();
let currentRoutes = [];

async function loadBuses() {
  const busNum = document.getElementById("busNumberInput").value.trim();
  const src = document.getElementById("sourceInput").value.trim();
  const dst = document.getElementById("destInput").value.trim();
  const onlyActive = document.getElementById("onlyActiveGpsCheck").checked;

  const params = new URLSearchParams();
  if (busNum) params.set("bus_number", busNum);
  if (src) params.set("source", src);
  if (dst) params.set("destination", dst);
  if (onlyActive) params.set("only_active_gps", "true");
  if (userCoords) {
    params.set("lat", String(userCoords.lat));
    params.set("lng", String(userCoords.lng));
  }

  const buses = await window.CC.apiFetch(`/api/buses/live?${params.toString()}`);
  document.getElementById("busCountBadge").textContent = `${buses.length} buses`;
  mapCtrl.clearMarkersByPrefix("bus-");

  const listEl = document.getElementById("busList");
  if (!buses.length) {
    listEl.innerHTML = `<div class="muted">No matching buses found.</div>`;
    return;
  }

  listEl.innerHTML = buses
    .map((b) => {
      const liveBadge = b.has_live_gps
        ? `<span class="badge badge-success">LIVE GPS • ${b.speed_kmh || 0} km/h</span>`
        : `<span class="badge badge-warning">GPS Offline (Waiting for Driver)</span>`;
      const etaText =
        b.has_live_gps && b.distance_km != null
          ? `Distance: <strong>${b.distance_km} km</strong> • Est. Arrival: <strong>~${b.eta_minutes} min</strong>`
          : b.has_live_gps
          ? `GPS active (${b.latitude.toFixed(4)}, ${b.longitude.toFixed(4)})`
          : "Location unavailable until authorized driver starts tracking.";

      if (b.has_live_gps) {
        mapCtrl.upsertMarker(`bus-${b.id}`, b.latitude, b.longitude, {
          title: `Bus ${b.bus_number}`,
          color: "#38bdf8",
          popupHtml: `<strong>${window.CC.escapeHtml(b.bus_number)}</strong><br>${window.CC.escapeHtml(b.route ? b.route.name : "Unassigned route")}<br>Status: ${window.CC.escapeHtml(b.operating_status)} (${window.CC.escapeHtml(b.availability)})`,
        });
      }

      return `
        <div class="stat-card" style="padding:14px;">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
            <strong>${window.CC.escapeHtml(b.bus_number)}</strong>
            ${liveBadge}
          </div>
          <div class="muted">${window.CC.escapeHtml(b.route ? `${b.route.route_code}: ${b.route.origin} → ${b.route.destination} (${b.route.direction})` : "No route assigned")}</div>
          <div style="font-size:0.86rem;">Status: <span class="badge">${window.CC.escapeHtml(b.operating_status)}</span> Availability: <span class="badge">${window.CC.escapeHtml(b.availability)}</span></div>
          <div class="muted" style="font-size:0.85rem;">${etaText}</div>
        </div>
      `;
    })
    .join("");
}

async function loadRoutes() {
  const src = document.getElementById("sourceInput").value.trim();
  const dst = document.getElementById("destInput").value.trim();
  const params = new URLSearchParams();
  if (src) params.set("source", src);
  if (dst) params.set("destination", dst);

  currentRoutes = await window.CC.apiFetch(`/api/buses/routes?${params.toString()}`);
  const routesEl = document.getElementById("routesList");
  if (!currentRoutes.length) {
    routesEl.innerHTML = `<div class="muted">No matching routes found.</div>`;
    return;
  }

  routesEl.innerHTML = currentRoutes
    .map(
      (r) => `
      <div class="stat-card" style="padding:14px;">
        <div style="display:flex; justify-content:space-between; gap:8px; align-items:center; flex-wrap:wrap;">
          <strong>${window.CC.escapeHtml(r.route_code)} — ${window.CC.escapeHtml(r.name)}</strong>
          <div style="display:flex; gap:6px;">
            <button class="btn btn-sm" onclick="showRouteOnMap(${r.id})">Show Stops</button>
            <button class="btn btn-sm btn-primary" onclick="saveFavRoute(${r.id}, ${r.stops[0] ? r.stops[0].id : 'null'})">★ Save</button>
          </div>
        </div>
        <div class="muted">${window.CC.escapeHtml(r.origin)} → ${window.CC.escapeHtml(r.destination)} • ${r.stops.length} stops</div>
        <div style="font-size:0.84rem; margin-top:4px;">${r.stops.map((s) => window.CC.escapeHtml(s.name)).join(" → ")}</div>
      </div>
    `
    )
    .join("");
}

window.showRouteOnMap = function (routeId) {
  const route = currentRoutes.find((r) => r.id === routeId);
  if (!route || !route.stops.length) return;
  mapCtrl.clearMarkersByPrefix("stop-");
  const pts = [];
  route.stops.forEach((s) => {
    pts.push([s.latitude, s.longitude]);
    mapCtrl.upsertMarker(`stop-${s.id}`, s.latitude, s.longitude, {
      title: s.name,
      color: "#8b5cf6",
      popupHtml: `<strong>Stop #${s.stop_order}: ${window.CC.escapeHtml(s.name)}</strong><br>${window.CC.escapeHtml(s.landmark || "")}`,
    });
  });
  mapCtrl.drawPolyline(pts, "#8b5cf6");
  mapCtrl.setCenter(route.stops[0].latitude, route.stops[0].longitude, 12);
};

window.saveFavRoute = async function (routeId, stopId) {
  if (!window.CC.getToken()) {
    window.CC.showToast("Sign In Required", "Sign in to save favourite routes.");
    return;
  }
  try {
    await window.CC.apiFetch("/api/buses/favourites", {
      method: "POST",
      body: JSON.stringify({ route_id: routeId, stop_id: stopId }),
    });
    window.CC.showToast("Route Saved", "Approaching-bus alerts enabled for this route.");
    await loadFavourites();
  } catch (err) {
    window.CC.showToast("Error", err.message);
  }
};

async function loadFavourites() {
  if (!window.CC.getToken()) return;
  try {
    const favs = await window.CC.apiFetch("/api/buses/favourites");
    const el = document.getElementById("favouritesList");
    if (!favs.length) {
      el.textContent = "No favourite routes saved yet. Click ★ Save on any route.";
      return;
    }
    el.innerHTML = favs
      .map(
        (f) => `
        <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 0; border-bottom:1px solid var(--border);">
          <div>
            <strong>${window.CC.escapeHtml(f.route_code)}</strong> — ${window.CC.escapeHtml(f.route_name)}
            ${f.stop_name ? `<div class="muted">Alert stop: ${window.CC.escapeHtml(f.stop_name)}</div>` : ""}
          </div>
          <button class="btn btn-sm btn-danger" onclick="deleteFav(${f.id})">Remove</button>
        </div>`
      )
      .join("");
  } catch {}
}

window.deleteFav = async function (favId) {
  await window.CC.apiFetch(`/api/buses/favourites/${favId}`, { method: "DELETE" });
  await loadFavourites();
};

document.getElementById("busSearchForm").onsubmit = async (e) => {
  e.preventDefault();
  await Promise.all([loadBuses(), loadRoutes()]);
};

document.getElementById("onlyActiveGpsCheck").onchange = loadBuses;

document.getElementById("busGpsBtn").onclick = async () => {
  try {
    userCoords = await window.CCMap.requestUserGPS();
    document.getElementById("busUserGpsLabel").textContent = `Your GPS: ${userCoords.lat.toFixed(5)}, ${userCoords.lng.toFixed(5)}`;
    mapCtrl.upsertMarker("me", userCoords.lat, userCoords.lng, { title: "You", color: "#10b981" });
    mapCtrl.setCenter(userCoords.lat, userCoords.lng, 13);
    await loadBuses();
  } catch (err) {
    window.CC.showToast("GPS Error", err.message);
  }
};

window.addEventListener("cc:ws-message", (e) => {
  const msg = e.detail;
  if (msg && (msg.event === "bus_location" || msg.event === "bus_tracking_stopped")) {
    loadBuses();
  }
});

(async () => {
  await mapCtrl.init(userCoords?.lat, userCoords?.lng, 12);
  if (userCoords) {
    document.getElementById("busUserGpsLabel").textContent = `Your GPS: ${userCoords.lat.toFixed(5)}, ${userCoords.lng.toFixed(5)}`;
    mapCtrl.upsertMarker("me", userCoords.lat, userCoords.lng, { title: "You", color: "#10b981" });
  }
  await Promise.all([loadBuses(), loadRoutes(), loadFavourites()]);
})();
