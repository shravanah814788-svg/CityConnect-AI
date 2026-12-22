window.CC.initAppShell("blind-assistance", "Blind Assistance");

let lastAnnouncement = window.t("safety_blind_disclaimer");
let userCoords = window.CCMap.getCachedGPS();

function announce(text) {
  lastAnnouncement = text;
  document.getElementById("blindLiveRegion").textContent = text;
  window.CCVoice.speak(text);
}

async function ensureGPS() {
  try {
    userCoords = await window.CCMap.requestUserGPS();
    if (userCoords.accuracy && userCoords.accuracy > 80) {
      announce(`Warning: GPS accuracy is weak (${Math.round(userCoords.accuracy)} meters). Move near open sky for reliable location.`);
    }
    return userCoords;
  } catch (err) {
    announce(`GPS signal unavailable: ${err.message}. Please enable location permission.`);
    return null;
  }
}

async function handleIntent(cmd) {
  if (cmd.intent === "where_am_i") {
    const gps = await ensureGPS();
    if (!gps) return;
    try {
      const geo = await window.CC.apiFetch(`/api/maps/geocode?lat=${gps.lat}&lng=${gps.lng}`);
      const addr = geo.results && geo.results[0] ? geo.results[0].formatted_address : `${gps.lat.toFixed(4)}, ${gps.lng.toFixed(4)}`;
      announce(`You are near ${addr}. GPS accuracy is ${Math.round(gps.accuracy || 0)} meters.`);
    } catch {
      announce(`Your coordinates are latitude ${gps.lat.toFixed(4)}, longitude ${gps.lng.toFixed(4)}.`);
    }
  } else if (cmd.intent === "nearest_bus_stop") {
    const gps = await ensureGPS();
    if (!gps) return;
    const stops = await window.CC.apiFetch(`/api/buses/stops/nearby?lat=${gps.lat}&lng=${gps.lng}&radius_km=25`);
    if (!stops.length) {
      announce("No nearby bus stops were found within 25 kilometers.");
      return;
    }
    const top = stops[0];
    announce(`Nearest bus stop is ${top.name}, ${top.distance_km} kilometers away, about ${top.walk_eta_min} minutes walk, on route ${top.route_code || ""}. ${window.t("safety_blind_disclaimer")}`);
  } else if (cmd.intent === "nearest_hospital") {
    const gps = await ensureGPS();
    if (!gps) return;
    const res = await window.CC.apiFetch(`/api/maps/nearby?lat=${gps.lat}&lng=${gps.lng}&category=hospital`);
    const places = res.places || [];
    if (!places.length) {
      announce("No verified hospitals found nearby. In an emergency, dial 108 or 112.");
      return;
    }
    const top = places[0];
    announce(`Nearest hospital is ${top.name}, ${top.distance_km} kilometers away at ${top.address}.`);
  } else if (cmd.intent === "emergency_sos") {
    await triggerBlindSOS();
  } else if (cmd.intent === "repeat_direction") {
    window.CCVoice.speak(lastAnnouncement);
  } else if (cmd.intent === "stop_navigation") {
    window.CCVoice.stopSpeaking();
    announce("Navigation stopped.");
  } else if (cmd.intent === "navigate_to" || cmd.intent === "start_navigation") {
    const dest = cmd.destination || "KSR Bengaluru Railway Station";
    const gps = await ensureGPS();
    if (!gps) return;
    const geo = await window.CC.apiFetch(`/api/maps/geocode?q=${encodeURIComponent(dest)}`);
    if (!geo.results || !geo.results.length) {
      announce(`Could not find ${dest}. Please speak a clearer landmark or open Voice Navigation.`);
      return;
    }
    const target = geo.results[0];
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

    const stepsEl = document.getElementById("blindRouteSteps");
    if (route.steps && route.steps.length) {
      stepsEl.innerHTML = route.steps.map((s) => `<div style="padding:8px 0; border-bottom:1px solid var(--border)"><strong>Step ${s.step_number}:</strong> ${window.CC.escapeHtml(s.instruction)} (${s.distance_meters} m)</div>`).join("");
      announce(`Walking route to ${target.formatted_address}: ${route.distance_km} kilometers, about ${route.duration_minutes} minutes. Step 1: ${route.steps[0].instruction}. Remember: GPS cannot detect obstacles or traffic signals.`);
    } else {
      stepsEl.innerHTML = `<div class="alert alert-warning">${window.CC.escapeHtml(route.notice || "Straight-line estimate only.")}</div>`;
      announce(`${target.formatted_address} is approximately ${route.distance_km} kilometers away, about ${route.duration_minutes} minutes walk. ${route.notice || ""} Remember: GPS cannot detect obstacles or traffic signals.`);
    }
  } else {
    announce("Command not recognized. Try saying: Where am I, Find nearest bus stop, Find nearest hospital, or Take me to the railway station.");
  }
}

async function triggerBlindSOS() {
  if (!window.CC.getToken()) {
    announce("You are not signed in. Please dial 112 or 108 on your phone immediately.");
    location.href = "tel:112";
    return;
  }
  const gps = await ensureGPS();
  if (!gps) return;
  try {
    const res = await window.CC.apiFetch("/api/ambulances/emergency-requests", {
      method: "POST",
      body: JSON.stringify({
        pickup_lat: gps.lat,
        pickup_lng: gps.lng,
        location_source: "gps",
        emergency_type: "blind_sos",
        notes: "SOS triggered from Blind Assistance",
        consent_share_location: true,
        notify_trusted_contacts: true,
      }),
    });
    announce(`Emergency SOS request ${res.request.id} submitted. Status is pending driver confirmation. For urgent help, call 112 or 108.`);
  } catch (err) {
    announce(`Emergency request error: ${err.message}. Please call 112 immediately.`);
  }
}

document.getElementById("speakCommandBtn").onclick = () => {
  announce("Listening. Please speak your command.");
  setTimeout(() => {
    window.CCVoice.listenOnce({
      onResult: async (transcript) => {
        document.getElementById("blindTextCmd").value = transcript;
        const parsed = window.CCVoice.parseVoiceCommand(transcript);
        await handleIntent(parsed);
      },
      onError: (err) => announce(`Voice input error: ${err}`),
    });
  }, 900);
};

document.getElementById("blindTypedCommandForm").onsubmit = async (e) => {
  e.preventDefault();
  const txt = document.getElementById("blindTextCmd").value.trim();
  if (!txt) return;
  await handleIntent(window.CCVoice.parseVoiceCommand(txt));
};

document.getElementById("cmdWhereAmI").onclick = () => handleIntent({ intent: "where_am_i" });
document.getElementById("cmdNearestStop").onclick = () => handleIntent({ intent: "nearest_bus_stop" });
document.getElementById("cmdNearestHospital").onclick = () => handleIntent({ intent: "nearest_hospital" });
document.getElementById("cmdRailwayNav").onclick = () => handleIntent({ intent: "navigate_to", destination: "KSR Bengaluru Railway Station" });
document.getElementById("cmdRepeat").onclick = () => handleIntent({ intent: "repeat_direction" });
document.getElementById("blindSosBtn").onclick = triggerBlindSOS;

document.getElementById("cmdShareTrusted").onclick = async () => {
  if (!window.CC.getToken()) {
    announce("Please sign in to share your live location with trusted contacts.");
    return;
  }
  const gps = await ensureGPS();
  if (!gps) return;
  try {
    const track = await window.CC.apiFetch("/api/tracking/start", {
      method: "POST",
      body: JSON.stringify({
        vehicle_type: "user_sos",
        consent_granted: true,
        consent_text: "Visually impaired user explicitly shared live safety GPS with trusted contacts.",
      }),
    });
    await window.CC.apiFetch("/api/tracking/location", {
      method: "POST",
      body: JSON.stringify({ session_id: track.session_id, latitude: gps.lat, longitude: gps.lng, accuracy_m: gps.accuracy }),
    });
    localStorage.setItem("cc_active_tracking_session", JSON.stringify({ session_id: track.session_id, vehicle_type: "user_sos" }));
    window.CC.renderTrackingBanner();
    announce("Live location sharing is now active and visible on screen. Tap Stop Sharing anytime to turn it off.");
  } catch (err) {
    announce(`Could not start location sharing: ${err.message}`);
  }
};

document.getElementById("blindContrastBtn").onclick = () => {
  const next = localStorage.getItem("cc_high_contrast") === "true" ? "false" : "true";
  localStorage.setItem("cc_high_contrast", next);
  window.CC.applyDOMPrefs();
  announce(`High contrast mode ${next === "true" ? "enabled" : "disabled"}.`);
};

document.getElementById("blindLargeTextBtn").onclick = () => {
  const next = localStorage.getItem("cc_large_text") === "true" ? "false" : "true";
  localStorage.setItem("cc_large_text", next);
  window.CC.applyDOMPrefs();
  announce(`Large text ${next === "true" ? "enabled" : "disabled"}.`);
};

document.getElementById("blindLangBtn").onclick = () => {
  const next = (localStorage.getItem("cc_lang") || "en") === "en" ? "kn" : "en";
  localStorage.setItem("cc_lang", next);
  announce(next === "kn" ? "ಕನ್ನಡ ಭಾಷೆಯನ್ನು ಆಯ್ಕೆ ಮಾಡಲಾಗಿದೆ." : "English voice language selected.");
};
