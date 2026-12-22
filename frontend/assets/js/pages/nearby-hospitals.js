window.CC.initAppShell("nearby-hospitals", "Nearby Hospitals & City Places");

const mapCtrl = new window.CCMap.SmartMapController("hospitalsMap", "hospitalsMapStatus");
let userCoords = window.CCMap.getCachedGPS();

async function loadNearby() {
  const cat = document.getElementById("placeCategorySelect").value;
  const search = document.getElementById("placeSearchInput").value.trim().toLowerCase();
  const cfg = await window.CCMap.getPublicConfig();
  const lat = userCoords ? userCoords.lat : cfg.default_center.lat;
  const lng = userCoords ? userCoords.lng : cfg.default_center.lng;

  const data = await window.CC.apiFetch(`/api/maps/nearby?lat=${lat}&lng=${lng}&category=${encodeURIComponent(cat)}&language=${localStorage.getItem("cc_lang") || "en"}`);
  document.getElementById("placesNotice").textContent = data.notice || `Source: ${data.source}`;

  let places = data.places || [];
  if (cat === "all") {
    const allDb = await window.CC.apiFetch(`/api/city/places?lat=${lat}&lng=${lng}`);
    const seen = new Set(places.map((p) => p.name));
    allDb.forEach((p) => {
      if (!seen.has(p.name)) places.push({ ...p, directions_url: `https://www.google.com/maps/dir/?api=1&destination=${p.latitude},${p.longitude}`, source: "verified_database" });
    });
  }
  if (search) {
    places = places.filter((p) => p.name.toLowerCase().includes(search) || (p.address || "").toLowerCase().includes(search));
  }

  mapCtrl.clearMarkersByPrefix("np-");
  const listEl = document.getElementById("placesResults");
  if (!places.length) {
    listEl.innerHTML = `<div class="muted">No places matched your search.</div>`;
    return;
  }

  listEl.innerHTML = places.map((p, idx) => {
    mapCtrl.upsertMarker(`np-${idx}`, p.latitude, p.longitude, {
      title: p.name,
      color: cat === "hospital" ? "#ef4444" : "#4f7cff",
      popupHtml: `<strong>${window.CC.escapeHtml(p.name)}</strong><br>${window.CC.escapeHtml(p.address)}`,
    });
    return `
      <div class="stat-card" style="padding:12px;">
        <div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <strong>${window.CC.escapeHtml(p.name)}</strong>
          <span class="badge">${p.distance_km != null ? `${p.distance_km} km` : "Verified"}</span>
        </div>
        <div class="muted">${window.CC.escapeHtml(p.address)}</div>
        <div style="display:flex; gap:10px; flex-wrap:wrap; margin-top:6px; font-size:0.86rem;">
          ${p.phone ? `<a href="tel:${window.CC.escapeHtml(p.phone)}" style="color:var(--success)">📞 ${window.CC.escapeHtml(p.phone)}</a>` : ""}
          <a href="${p.directions_url}" target="_blank" rel="noopener" style="color:var(--primary)">Directions →</a>
        </div>
      </div>
    `;
  }).join("");
}

document.getElementById("findNearbyBtn").onclick = async () => {
  try {
    userCoords = await window.CCMap.requestUserGPS();
    mapCtrl.upsertMarker("me", userCoords.lat, userCoords.lng, { title: "Your Location", color: "#10b981" });
    mapCtrl.setCenter(userCoords.lat, userCoords.lng, 13);
  } catch (err) {
    window.CC.showToast("Using Default City Center", err.message);
  }
  await loadNearby();
};

document.getElementById("placeCategorySelect").onchange = loadNearby;
document.getElementById("placeSearchInput").oninput = loadNearby;

(async () => {
  await mapCtrl.init(userCoords?.lat, userCoords?.lng, 12);
  if (userCoords) mapCtrl.upsertMarker("me", userCoords.lat, userCoords.lng, { title: "Your Location", color: "#10b981" });
  await loadNearby();
})();
