window.CC.initAppShell("voice-navigation", "Voice Turn-by-Turn Navigation");

const mapCtrl = new window.CCMap.SmartMapController("voiceNavMap", "voiceNavMapStatus");
let steps = [];
let currentStepIdx = 0;
let watchId = null;
let destCoords = null;

function setSpoken(text) {
  document.getElementById("navSpokenBanner").textContent = text;
  window.CCVoice.speak(text);
}

function haversineMeters(lat1, lng1, lat2, lng2) {
  const R = 6371000;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function renderSteps() {
  const box = document.getElementById("voiceNavStepsList");
  if (!steps.length) {
    box.textContent = "Direct distance estimate active (add GOOGLE_MAPS_SERVER_API_KEY in .env for street-by-street walking turns).";
    return;
  }
  box.innerHTML = steps
    .map((s, idx) => `
      <div style="padding:10px; border-radius:10px; margin-bottom:6px; border:1px solid ${idx === currentStepIdx ? "var(--primary)" : "var(--border)"}; background:${idx === currentStepIdx ? "rgba(79,124,255,0.16)" : "transparent"};">
        <strong>Step ${s.step_number}:</strong> ${window.CC.escapeHtml(s.instruction)}<br>
        <span class="muted">${s.distance_meters} meters</span>
      </div>`
    )
    .join("");
}

function startGpsWatch() {
  if (watchId != null || !navigator.geolocation) return;
  watchId = navigator.geolocation.watchPosition(
    (pos) => {
      const { latitude, longitude, accuracy } = pos.coords;
      document.getElementById("voiceNavGpsWatch").textContent = `Live GPS: ${latitude.toFixed(5)}, ${longitude.toFixed(5)} (±${Math.round(accuracy)}m)`;
      mapCtrl.upsertMarker("me", latitude, longitude, { title: "Your Position", color: "#10b981" });

      if (accuracy > 75) {
        setSpoken(`GPS signal weakened, accuracy ${Math.round(accuracy)} meters. Please proceed carefully.`);
      }
      if (destCoords) {
        const distToDest = haversineMeters(latitude, longitude, destCoords.lat, destCoords.lng);
        if (distToDest <= 35) {
          setSpoken("You have arrived near your destination. Stopping navigation.");
          stopNavigation(false);
          return;
        }
      }
      if (steps[currentStepIdx] && steps[currentStepIdx].end_lat != null) {
        const stepEndDist = haversineMeters(latitude, longitude, steps[currentStepIdx].end_lat, steps[currentStepIdx].end_lng);
        if (stepEndDist <= 22 && currentStepIdx < steps.length - 1) {
          currentStepIdx += 1;
          renderSteps();
          setSpoken(`Next direction: ${steps[currentStepIdx].instruction}, for ${steps[currentStepIdx].distance_meters} meters.`);
        } else if (steps[currentStepIdx].start_lat != null) {
          const offRouteDist = haversineMeters(latitude, longitude, steps[currentStepIdx].start_lat, steps[currentStepIdx].start_lng);
          if (offRouteDist > Math.max(120, (steps[currentStepIdx].distance_meters || 50) + 70)) {
            setSpoken("Route deviation detected. Consider recalculating your walking route.");
          }
        }
      }
    },
    (err) => {
      document.getElementById("voiceNavGpsWatch").textContent = `GPS Signal Lost: ${err.message}`;
      setSpoken(`GPS signal lost: ${err.message}. Pause in a safe area until signal returns.`);
    },
    { enableHighAccuracy: true, maximumAge: 3000, timeout: 10000 }
  );
}

function stopNavigation(announceStop = true) {
  if (watchId != null && navigator.geolocation) {
    navigator.geolocation.clearWatch(watchId);
    watchId = null;
  }
  document.getElementById("voiceNavGpsWatch").textContent = "GPS Watch: Stopped";
  if (announceStop) setSpoken("Navigation stopped.");
}

document.getElementById("voiceDictateDestBtn").onclick = () => {
  window.CCVoice.listenOnce({
    onResult: (text) => {
      document.getElementById("voiceDestInput").value = text;
      setSpoken(`Destination set to ${text}. Press Start Voice Nav.`);
    },
    onError: (err) => setSpoken(`Speech error: ${err}`),
  });
};

document.getElementById("voiceNavForm").onsubmit = async (e) => {
  e.preventDefault();
  const destQuery = document.getElementById("voiceDestInput").value.trim();
  if (!destQuery) return;
  try {
    const gps = await window.CCMap.requestUserGPS();
    const geo = await window.CC.apiFetch(`/api/maps/geocode?q=${encodeURIComponent(destQuery)}`);
    if (!geo.results || !geo.results.length) {
      setSpoken(`Could not locate ${destQuery}. Please check the place name.`);
      return;
    }
    const target = geo.results[0];
    destCoords = { lat: target.latitude, lng: target.longitude };

    const route = await window.CC.apiFetch("/api/maps/route", {
      method: "POST",
      body: JSON.stringify({
        origin_lat: gps.lat,
        origin_lng: gps.lng,
        dest_lat: target.latitude,
        dest_lng: target.longitude,
        mode: "WALK",
        language: localStorage.getItem("cc_lang") || "en",
      }),
    });

    steps = route.steps || [];
    currentStepIdx = 0;
    renderSteps();

    mapCtrl.upsertMarker("me", gps.lat, gps.lng, { title: "Start", color: "#10b981" });
    mapCtrl.upsertMarker("dest", target.latitude, target.longitude, { title: target.formatted_address, color: "#ef4444" });
    mapCtrl.drawPolyline(route.polyline || [[gps.lat, gps.lng], [target.latitude, target.longitude]], "#38bdf8");
    mapCtrl.setCenter(gps.lat, gps.lng, 14);

    if (steps.length) {
      setSpoken(`Starting walking navigation to ${target.formatted_address}. Total ${route.distance_km} kilometers, ${route.duration_minutes} minutes. Step 1: ${steps[0].instruction}. Remember: GPS cannot detect potholes or traffic signals.`);
    } else {
      setSpoken(`${target.formatted_address} is approximately ${route.distance_km} kilometers away (${route.duration_minutes} minutes walk). ${route.notice || ""}`);
    }
    startGpsWatch();
  } catch (err) {
    setSpoken(`Navigation could not start: ${err.message}`);
  }
};

document.getElementById("navNextStepBtn").onclick = () => {
  if (currentStepIdx < steps.length - 1) {
    currentStepIdx += 1;
    renderSteps();
    setSpoken(`Step ${steps[currentStepIdx].step_number}: ${steps[currentStepIdx].instruction}, ${steps[currentStepIdx].distance_meters} meters.`);
  }
};
document.getElementById("navPrevStepBtn").onclick = () => {
  if (currentStepIdx > 0) {
    currentStepIdx -= 1;
    renderSteps();
    setSpoken(`Step ${steps[currentStepIdx].step_number}: ${steps[currentStepIdx].instruction}, ${steps[currentStepIdx].distance_meters} meters.`);
  }
};
document.getElementById("navRepeatBtn").onclick = () => {
  window.CCVoice.speak(document.getElementById("navSpokenBanner").textContent);
};
document.getElementById("navStopBtn").onclick = () => stopNavigation(true);

(async () => {
  const gps = window.CCMap.getCachedGPS();
  await mapCtrl.init(gps?.lat, gps?.lng, 13);
})();
