window.CC.initAppShell("stop-alerts", "Smart Person Stop Alert System");

const mapCtrl = new window.CCMap.SmartMapController("saMap", "saMapStatus");
let routesCache = [];
let busesCache = [];
let activeJourney = null;
let watchId = null;
let localTriggered = new Set();

function haversineMeters(lat1, lng1, lat2, lng2) {
  const R = 6371000;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function speakWithMode(partsOrText, langMode) {
  if (Array.isArray(partsOrText) && partsOrText.length) {
    window.CCVoice.speakBilingual(partsOrText);
    return;
  }
  if (langMode === "kn+en" && typeof partsOrText === "string" && partsOrText.includes("|")) {
    const [knPart, enPart] = partsOrText.split("|").map((s) => s.trim());
    window.CCVoice.speakBilingual([
      { lang: "kn-IN", text: knPart },
      { lang: "en-IN", text: enPart },
    ]);
    return;
  }
  window.CCVoice.speak(partsOrText, langMode === "kn" ? "kn-IN" : "en-IN");
}

function setLiveStatus(text, speakNow = false, spokenParts = null) {
  document.getElementById("saLiveRegion").textContent = text;
  if (speakNow) {
    const langMode = document.getElementById("saLang").value;
    speakWithMode(spokenParts || text, langMode);
  }
}

function updateMuteUi() {
  const muted = window.CCVoice.isMuted();
  const text = muted ? "🔇 Voice Muted" : "🔊 Voice Active";
  document.getElementById("saMuteBtn").textContent = text;
  document.getElementById("saBlindMuteBig").textContent = text;
}

function toggleMute() {
  window.CCVoice.setMuted(!window.CCVoice.isMuted());
  updateMuteUi();
}

function updateNetworkBanner() {
  const el = document.getElementById("saNetStatus");
  el.textContent = navigator.onLine
    ? "Online • Real-time GPS & WebSocket ready"
    : "Offline Mode • Local GPS distance & spoken voice alerts remain active";
}
window.addEventListener("online", updateNetworkBanner);
window.addEventListener("offline", updateNetworkBanner);
updateNetworkBanner();

// Voice volume & rate controls
const volSlider = document.getElementById("saVolume");
const rateSlider = document.getElementById("saRate");
volSlider.value = String(window.CCVoice.getVolume());
rateSlider.value = localStorage.getItem("cc_voice_rate") || "1.0";
document.getElementById("saVolLabel").textContent = String(Math.round(parseFloat(volSlider.value) * 100));
document.getElementById("saRateLabel").textContent = rateSlider.value;

volSlider.oninput = () => {
  window.CCVoice.setVolume(parseFloat(volSlider.value));
  document.getElementById("saVolLabel").textContent = String(Math.round(parseFloat(volSlider.value) * 100));
};
rateSlider.oninput = () => {
  localStorage.setItem("cc_voice_rate", rateSlider.value);
  document.getElementById("saRateLabel").textContent = rateSlider.value;
};

document.getElementById("saLang").value = localStorage.getItem("cc_stop_alert_lang") || "kn+en";
document.getElementById("saMuteBtn").onclick = toggleMute;
document.getElementById("saBlindMuteBig").onclick = toggleMute;
document.getElementById("saRepeatBtn").onclick = () => window.CCVoice.repeatLast();
document.getElementById("saBlindRepeatBig").onclick = () => window.CCVoice.repeatLast();
document.getElementById("saBlindSosBig").onclick = () => { location.href = "/emergency-sos.html"; };

document.getElementById("saEnableNotifBtn").onclick = async () => {
  if (!("Notification" in window)) {
    window.CC.showToast("Unsupported", "Browser notifications are not supported here.");
    return;
  }
  const perm = await Notification.requestPermission();
  window.CC.showToast("Notification Permission", `Status: ${perm}`);
};

document.getElementById("saMode").onchange = () => {
  const mode = document.getElementById("saMode").value;
  document.getElementById("saBusPickerBox").style.display = mode === "bus_passenger" ? "block" : "none";
  document.getElementById("saBlindBigControls").style.display = mode === "blind_mode" ? "grid" : "none";
  if (mode === "blind_mode") {
    localStorage.setItem("cc_large_text", "true");
    window.CC.applyDOMPrefs();
    setLiveStatus("Blind Person Stop Alert Mode activated. Choose your stop and press Start Stop Alert Journey.", true);
  }
};

async function loadRoutesAndBuses() {
  [routesCache, busesCache] = await Promise.all([
    window.CC.apiFetch("/api/buses/routes"),
    window.CC.apiFetch("/api/buses/live"),
  ]);
  const rSel = document.getElementById("saRouteSelect");
  rSel.innerHTML = routesCache.map((r) => `<option value="${r.id}">${window.CC.escapeHtml(r.route_code)} — ${window.CC.escapeHtml(r.name)}</option>`).join("");
  populateStopsForSelectedRoute();
}

function populateStopsForSelectedRoute() {
  const routeId = parseInt(document.getElementById("saRouteSelect").value, 10);
  const route = routesCache.find((r) => r.id === routeId);
  const sSel = document.getElementById("saStopSelect");
  if (!route) return;
  sSel.innerHTML = route.stops.map((s) => `<option value="${s.id}">${s.stop_order}. ${window.CC.escapeHtml(s.name)}</option>`).join("");

  const bSel = document.getElementById("saBusSelect");
  const matchingBuses = busesCache.filter((b) => b.route && b.route.id === routeId);
  bSel.innerHTML = `<option value="">Any active bus on route ${window.CC.escapeHtml(route.route_code)}</option>` +
    matchingBuses.map((b) => `<option value="${b.id}">${window.CC.escapeHtml(b.bus_number)} (${b.has_live_gps ? "LIVE GPS" : "Offline"})</option>`).join("");

  applySelectedStopToFields();
}

function applySelectedStopToFields() {
  if (document.getElementById("saMode").value !== "bus_passenger") return;
  const routeId = parseInt(document.getElementById("saRouteSelect").value, 10);
  const stopId = parseInt(document.getElementById("saStopSelect").value, 10);
  const route = routesCache.find((r) => r.id === routeId);
  const stop = route && route.stops.find((s) => s.id === stopId);
  if (!stop) return;
  document.getElementById("saDestName").value = stop.name;
  document.getElementById("saDestLat").value = String(stop.latitude);
  document.getElementById("saDestLng").value = String(stop.longitude);
  mapCtrl.upsertMarker("dest", stop.latitude, stop.longitude, { title: stop.name, color: "#ef4444" });
  mapCtrl.setCenter(stop.latitude, stop.longitude, 13);
}

document.getElementById("saRouteSelect").onchange = populateStopsForSelectedRoute;
document.getElementById("saStopSelect").onchange = applySelectedStopToFields;

document.getElementById("saLookupDestBtn").onclick = async () => {
  const q = document.getElementById("saDestSearch").value.trim();
  if (!q) return;
  const res = await window.CC.apiFetch(`/api/maps/geocode?q=${encodeURIComponent(q)}`);
  const box = document.getElementById("saSearchResults");
  const list = res.results || [];
  if (!list.length) {
    box.innerHTML = `<div class="muted">${window.CC.escapeHtml(res.notice || "No matching places found.")}</div>`;
    return;
  }
  box.innerHTML = list.map((item, i) => `
    <button type="button" class="btn btn-sm" style="justify-content:flex-start; text-align:left;" data-idx="${i}">
      📍 ${window.CC.escapeHtml(item.formatted_address)}
    </button>
  `).join("");
  box.querySelectorAll("button[data-idx]").forEach((btn) => {
    btn.onclick = () => {
      const chosen = list[parseInt(btn.getAttribute("data-idx"), 10)];
      document.getElementById("saDestName").value = chosen.formatted_address;
      document.getElementById("saDestLat").value = String(chosen.latitude);
      document.getElementById("saDestLng").value = String(chosen.longitude);
      mapCtrl.upsertMarker("dest", chosen.latitude, chosen.longitude, { title: chosen.formatted_address, color: "#ef4444" });
      mapCtrl.setCenter(chosen.latitude, chosen.longitude, 14);
      box.innerHTML = "";
    };
  });
};

function renderJourneyState(j) {
  activeJourney = j;
  if (!j) return;
  document.getElementById("saUserDist").textContent = j.last_distance_m != null ? `${Math.round(j.last_distance_m)} m` : "--";
  document.getElementById("saBusDist").textContent = j.last_bus_distance_m != null ? `${Math.round(j.last_bus_distance_m)} m` : (j.mode === "bus_passenger" ? "Waiting Bus GPS" : "N/A");
  document.getElementById("saEta").textContent = j.last_eta_min != null ? `~${j.last_eta_min} min` : "--";
  document.getElementById("saJourneyStatus").textContent = j.status.toUpperCase();
  document.getElementById("saStages").textContent = (j.triggered_stages && j.triggered_stages.length) ? j.triggered_stages.join(", ") : "Waiting";
  document.getElementById("saStopBtn").disabled = j.status !== "active";
  document.getElementById("saStartBtn").disabled = j.status === "active";

  if (j.bus_tracking && j.bus_tracking.has_live_gps) {
    document.getElementById("saBusState").textContent = `Bus ${j.bus_tracking.bus_number} LIVE`;
    mapCtrl.upsertMarker("live-bus", j.bus_tracking.latitude, j.bus_tracking.longitude, {
      title: `Bus ${j.bus_tracking.bus_number}`,
      color: "#38bdf8",
    });
  }
}

function localOfflineCheck(lat, lng) {
  if (!activeJourney || activeJourney.status !== "active") return;
  const distM = Math.round(haversineMeters(lat, lng, activeJourney.dest_lat, activeJourney.dest_lng));
  document.getElementById("saUserDist").textContent = `${distM} m`;
  const langMode = activeJourney.language || "kn+en";
  if (distM <= 60 && !localTriggered.has("passenger_arrived")) {
    localTriggered.add("passenger_arrived");
    const kn = "ನೀವು ನಿಮ್ಮ ಗಮ್ಯಸ್ಥಾನ ತಲುಪಿದ್ದೀರಿ.";
    const en = "Your destination has arrived.";
    if (langMode === "kn+en") {
      setLiveStatus(`${kn} | ${en}`, true, [{ lang: "kn-IN", text: kn }, { lang: "en-IN", text: en }]);
    } else {
      setLiveStatus(langMode === "kn" ? kn : en, true);
    }
  } else {
    for (const t of activeJourney.thresholds_m || [500, 100]) {
      const key = `passenger_${t}m`;
      if (distM <= t && !localTriggered.has(key)) {
        localTriggered.add(key);
        const kn = t <= 150 ? "ನಿಮ್ಮ ಬಸ್ ನಿಲ್ದಾಣ ಹತ್ತಿರ ಬರುತ್ತಿದೆ. ದಯವಿಟ್ಟು ಇಳಿಯಲು ಸಿದ್ಧರಾಗಿ." : `ನಿಮ್ಮ ಗಮ್ಯಸ್ಥಾನ ${t} ಮೀಟರ್ ದೂರದಲ್ಲಿದೆ. ನಿಮ್ಮ ಬಸ್ ನಿಲ್ದಾಣ ಹತ್ತಿರ ಬರುತ್ತಿದೆ.`;
        const en = t === 500 ? "Your destination is 500 meters away. Please get ready to exit." : `Your bus stop is approaching (${t} meters away).`;
        if (langMode === "kn+en") {
          setLiveStatus(`${kn} | ${en}`, true, [{ lang: "kn-IN", text: kn }, { lang: "en-IN", text: en }]);
        } else {
          setLiveStatus(langMode === "kn" ? kn : en, true);
        }
        break;
      }
    }
  }
}

function startPassengerWatch() {
  if (watchId != null || !navigator.geolocation) return;
  watchId = navigator.geolocation.watchPosition(
    async (pos) => {
      if (!activeJourney || activeJourney.status !== "active") return;
      const { latitude, longitude, accuracy, speed } = pos.coords;
      document.getElementById("saUserGpsState").textContent = `GPS ±${Math.round(accuracy || 0)}m`;
      mapCtrl.upsertMarker("me", latitude, longitude, { title: "Your Live GPS", color: "#10b981" });

      if (accuracy && accuracy > 120) {
        setLiveStatus("Warning: GPS signal accuracy is weak.", activeJourney.mode === "blind_mode");
      }

      if (!navigator.onLine) {
        localOfflineCheck(latitude, longitude);
        return;
      }

      try {
        const res = await window.CC.apiFetch(`/api/stop-alerts/journeys/${activeJourney.id}/location`, {
          method: "POST",
          body: JSON.stringify({ latitude, longitude, accuracy_m: accuracy, speed_mps: speed }),
        });
        renderJourneyState(res.journey);
        (res.triggered_alerts || []).forEach((al) => {
          localTriggered.add(al.stage);
          setLiveStatus(`${al.title}: ${al.spoken_text}`, !al.voice_muted, al.spoken_parts || null);
        });
        if (res.journey.status === "arrived") {
          stopPassengerWatch();
          loadDeliveryLogs();
        }
      } catch {
        localOfflineCheck(latitude, longitude);
      }
    },
    async (err) => {
      document.getElementById("saUserGpsState").textContent = `Signal lost: ${err.message}`;
      const isKn = document.getElementById("saLang").value === "kn";
      setLiveStatus(isKn ? "GPS ಸಿಗ್ನಲ್ ಕಡಿತಗೊಂಡಿದೆ." : `GPS tracking interrupted: ${err.message}`, true);
      if (activeJourney && navigator.onLine) {
        try { await window.CC.apiFetch(`/api/stop-alerts/journeys/${activeJourney.id}/signal-lost`, { method: "POST" }); } catch {}
      }
    },
    { enableHighAccuracy: true, maximumAge: 3000, timeout: 12000 }
  );
}

function stopPassengerWatch() {
  if (watchId != null && navigator.geolocation) {
    navigator.geolocation.clearWatch(watchId);
    watchId = null;
  }
}

async function loadDeliveryLogs() {
  if (!activeJourney || !window.CC.getToken()) return;
  try {
    const logs = await window.CC.apiFetch(`/api/stop-alerts/journeys/${activeJourney.id}/delivery-logs`);
    const box = document.getElementById("saDeliveryLogs");
    if (!logs.length) {
      box.textContent = "No delivery events logged yet for this journey.";
      return;
    }
    box.innerHTML = logs.map((l) => `
      <div style="padding:8px 0; border-bottom:1px solid var(--border); font-size:0.86rem;">
        <strong>${window.CC.escapeHtml(l.channel)}</strong> • ${window.CC.escapeHtml(l.stage)}
        <span class="badge ${l.provider_status === "delivered_to_provider" ? "badge-success" : "badge-warning"}">${window.CC.escapeHtml(l.provider_status)}</span>
        <div class="muted">${window.CC.escapeHtml(l.message_body)}</div>
      </div>
    `).join("");
  } catch {}
}

document.getElementById("stopAlertForm").onsubmit = async (e) => {
  e.preventDefault();
  if (!window.CC.getToken()) {
    location.href = "/login.html";
    return;
  }
  const mode = document.getElementById("saMode").value;
  const lang = document.getElementById("saLang").value;
  localStorage.setItem("cc_stop_alert_lang", lang);

  const thresholds = [];
  document.querySelectorAll(".sa-thresh:checked").forEach((cb) => thresholds.push(parseInt(cb.value, 10)));
  const customVal = parseInt(document.getElementById("saCustomThresh").value, 10);
  if (Number.isFinite(customVal) && customVal >= 50) thresholds.push(customVal);

  const body = {
    mode,
    destination_name: document.getElementById("saDestName").value.trim(),
    dest_lat: parseFloat(document.getElementById("saDestLat").value),
    dest_lng: parseFloat(document.getElementById("saDestLng").value),
    route_id: mode === "bus_passenger" ? parseInt(document.getElementById("saRouteSelect").value, 10) : null,
    stop_id: mode === "bus_passenger" ? parseInt(document.getElementById("saStopSelect").value, 10) : null,
    bus_id: mode === "bus_passenger" && document.getElementById("saBusSelect").value ? parseInt(document.getElementById("saBusSelect").value, 10) : null,
    thresholds_m: thresholds.length ? thresholds : [500, 100],
    consent_granted: document.getElementById("saConsentCheck").checked,
    trusted_contact_sms_consent: document.getElementById("saSmsConsentCheck").checked,
    language: lang,
    voice_muted: window.CCVoice.isMuted(),
  };

  try {
    localTriggered = new Set();
    const res = await window.CC.apiFetch("/api/stop-alerts/journeys", { method: "POST", body: JSON.stringify(body) });
    renderJourneyState(res.journey);
    mapCtrl.upsertMarker("dest", res.journey.dest_lat, res.journey.dest_lng, { title: res.journey.destination_name, color: "#ef4444" });
    mapCtrl.setCenter(res.journey.dest_lat, res.journey.dest_lng, 13);
    const knStart = `${res.journey.destination_name} ಗೆ ನಿಲ್ದಾಣ ಎಚ್ಚರಿಕೆ ಪ್ರಾರಂಭವಾಗಿದೆ. 500 ಮೀಟರ್ ಮೊದಲ ಎಚ್ಚರಿಕೆ ಸಕ್ರಿಯವಾಗಿದೆ.`;
    const enStart = `Stop Alert journey started for ${res.journey.destination_name}. First alert at 500 meters.`;
    if (lang === "kn+en") {
      setLiveStatus(`${knStart} | ${enStart}`, true, [{ lang: "kn-IN", text: knStart }, { lang: "en-IN", text: enStart }]);
    } else {
      setLiveStatus(lang === "kn" ? knStart : enStart, true);
    }
    startPassengerWatch();
    await loadDeliveryLogs();
  } catch (err) {
    window.CC.showToast("Could Not Start", err.message);
  }
};

document.getElementById("saStopBtn").onclick = async () => {
  if (!activeJourney) return;
  stopPassengerWatch();
  const updated = await window.CC.apiFetch(`/api/stop-alerts/journeys/${activeJourney.id}/stop`, { method: "POST" });
  renderJourneyState(updated);
  setLiveStatus("Stop Alert journey ended. GPS tracking stopped.", true);
};

document.getElementById("saRefreshLogsBtn").onclick = loadDeliveryLogs;

window.addEventListener("cc:ws-message", (e) => {
  const msg = e.detail;
  if (msg && msg.event === "stop_alert_triggered" && activeJourney && msg.journey_id === activeJourney.id) {
    setLiveStatus(`${msg.title}: ${msg.spoken_text}`, false);
    window.CC.apiFetch("/api/stop-alerts/journeys/active").then((d) => { if (d.active) renderJourneyState(d.journey); });
    loadDeliveryLogs();
  }
});

(async () => {
  updateMuteUi();
  await mapCtrl.init(undefined, undefined, 12);
  await loadRoutesAndBuses();
  if (window.CC.getToken()) {
    try {
      const act = await window.CC.apiFetch("/api/stop-alerts/journeys/active");
      if (act.active && act.journey) {
        renderJourneyState(act.journey);
        startPassengerWatch();
        await loadDeliveryLogs();
      }
    } catch {}
  }
})();
