window.CC.initAppShell("emergency-sos", "Emergency SOS");

async function loadHelplines() {
  const data = await window.CC.apiFetch("/api/city/emergency-helplines");
  const grid = document.getElementById("helplinesGrid");
  grid.innerHTML = data.helplines
    .map(
      (h) => `
      <a href="tel:${window.CC.escapeHtml(h.number)}" class="stat-card" style="border-color:rgba(239,68,68,0.35);">
        <span class="muted">${window.CC.escapeHtml(h.service)}</span>
        <span class="stat-value" style="color:#fca5a5; -webkit-text-fill-color:#fca5a5;">${window.CC.escapeHtml(h.number)}</span>
        <span style="font-weight:700; font-size:0.86rem;">📞 Tap to Call</span>
      </a>`
    )
    .join("");
}

async function loadTrustedContacts() {
  if (!window.CC.getToken()) return;
  try {
    const contacts = await window.CC.apiFetch("/api/auth/trusted-contacts");
    const el = document.getElementById("sosTrustedContacts");
    if (!contacts.length) {
      el.innerHTML = `No trusted contacts added yet. <a href="/profile.html" style="color:var(--primary)">Add contacts →</a>`;
      return;
    }
    el.innerHTML = contacts
      .map(
        (c) => `
        <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 0; border-bottom:1px solid var(--border);">
          <div><strong>${window.CC.escapeHtml(c.name)}</strong> (${window.CC.escapeHtml(c.relationship)})</div>
          <a href="tel:${window.CC.escapeHtml(c.phone)}" class="btn btn-sm btn-danger">📞 ${window.CC.escapeHtml(c.phone)}</a>
        </div>`
      )
      .join("");
  } catch {}
}

document.getElementById("triggerSosBtn").onclick = async () => {
  const box = document.getElementById("sosResultBox");
  if (!window.CC.getToken()) {
    box.style.display = "block";
    box.className = "alert alert-warning";
    box.innerHTML = `Sign in to send an SOS alert to CityConnect dispatchers, OR call <a href="tel:112"><strong>112</strong></a> / <a href="tel:108"><strong>108</strong></a> immediately.`;
    return;
  }

  try {
    const coords = await window.CCMap.requestUserGPS();
    document.getElementById("sosLocationPreview").textContent = `Captured GPS: ${coords.lat.toFixed(5)}, ${coords.lng.toFixed(5)} (±${Math.round(coords.accuracy || 0)}m)`;

    const erRes = await window.CC.apiFetch("/api/ambulances/emergency-requests", {
      method: "POST",
      body: JSON.stringify({
        pickup_lat: coords.lat,
        pickup_lng: coords.lng,
        location_source: "gps",
        emergency_type: "sos_urgent",
        notes: "Triggered from One-Touch Emergency SOS",
        consent_share_location: true,
        notify_trusted_contacts: true,
      }),
    });

    const track = await window.CC.apiFetch("/api/tracking/start", {
      method: "POST",
      body: JSON.stringify({
        vehicle_type: "user_sos",
        emergency_request_id: erRes.request.id,
        consent_granted: true,
        consent_text: "Citizen triggered Emergency SOS and consented to live location sharing.",
      }),
    });

    await window.CC.apiFetch("/api/tracking/location", {
      method: "POST",
      body: JSON.stringify({
        session_id: track.session_id,
        latitude: coords.lat,
        longitude: coords.lng,
        accuracy_m: coords.accuracy,
      }),
    });

    localStorage.setItem("cc_active_tracking_session", JSON.stringify({ session_id: track.session_id, vehicle_type: "user_sos" }));
    window.CC.renderTrackingBanner();

    const contactLinks = (erRes.trusted_contacts_alert_list || [])
      .map((c) => `<a href="tel:${window.CC.escapeHtml(c.phone)}" class="btn btn-sm">${window.CC.escapeHtml(c.name)}: ${window.CC.escapeHtml(c.phone)}</a>`)
      .join(" ");

    box.style.display = "block";
    box.className = "alert alert-danger";
    box.innerHTML = `
      <strong>SOS Request #${erRes.request.id} Created — Status: Pending Authorized Driver Confirmation.</strong><br>
      Your live SOS GPS session (#${track.session_id}) is now visible and active. For immediate emergency dispatch, call <a href="tel:112"><strong>112</strong></a> or <a href="tel:108"><strong>108</strong></a>.
      ${contactLinks ? `<div style="margin-top:10px; display:flex; gap:8px; flex-wrap:wrap;">${contactLinks}</div>` : ""}
    `;
  } catch (err) {
    box.style.display = "block";
    box.className = "alert alert-warning";
    box.textContent = `Could not complete SOS GPS capture (${err.message}). Please dial 112 or 108 directly.`;
  }
};

loadHelplines();
loadTrustedContacts();
