window.CC.initAppShell("settings", "Settings & Accessibility");

document.getElementById("setTheme").value = localStorage.getItem("cc_theme") || "dark";
document.getElementById("setLang").value = localStorage.getItem("cc_lang") || "en";
document.getElementById("setHighContrast").checked = localStorage.getItem("cc_high_contrast") === "true";
document.getElementById("setLargeText").checked = localStorage.getItem("cc_large_text") === "true";
const vr = localStorage.getItem("cc_voice_rate") || "1.0";
document.getElementById("setVoiceRate").value = vr;
document.getElementById("voiceRateLabel").textContent = vr;

document.getElementById("setVoiceRate").oninput = (e) => {
  document.getElementById("voiceRateLabel").textContent = e.target.value;
};

async function loadSettings() {
  if (!window.CC.getToken()) return;
  try {
    const me = await window.CC.apiFetch("/api/auth/me");
    const p = me.preferences;
    if (p) {
      document.getElementById("setTheme").value = p.theme;
      document.getElementById("setLang").value = p.language;
      document.getElementById("setHighContrast").checked = p.high_contrast;
      document.getElementById("setLargeText").checked = p.large_text;
      document.getElementById("setBusAlerts").checked = p.bus_approach_alerts;
      document.getElementById("setVoiceRate").value = String(p.voice_rate);
      document.getElementById("voiceRateLabel").textContent = String(p.voice_rate);
    }
    const sessions = await window.CC.apiFetch("/api/tracking/my-sessions");
    const el = document.getElementById("mySessionsList");
    el.innerHTML = sessions.map((s) => `
      <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 0; border-bottom:1px solid var(--border); gap:8px;">
        <div>
          <strong>Session #${s.id} (${window.CC.escapeHtml(s.vehicle_type)})</strong>
          <div class="muted" style="font-size:0.82rem;">${window.CC.escapeHtml(s.consent_text)}</div>
        </div>
        ${s.is_active ? `<button class="btn btn-sm btn-danger" onclick="stopSess(${s.id})">Stop</button>` : `<span class="badge">Ended</span>`}
      </div>
    `).join("") || "No location-sharing sessions recorded.";
  } catch {}
}

window.stopSess = async function (id) {
  await window.CC.apiFetch(`/api/tracking/stop/${id}`, { method: "POST" });
  localStorage.removeItem("cc_active_tracking_session");
  window.CC.renderTrackingBanner();
  await loadSettings();
};

document.getElementById("settingsForm").onsubmit = async (e) => {
  e.preventDefault();
  const payload = {
    theme: document.getElementById("setTheme").value,
    language: document.getElementById("setLang").value,
    high_contrast: document.getElementById("setHighContrast").checked,
    large_text: document.getElementById("setLargeText").checked,
    voice_rate: parseFloat(document.getElementById("setVoiceRate").value),
    bus_approach_alerts: document.getElementById("setBusAlerts").checked,
  };
  window.CC.applyPreferences(payload);
  if (window.CC.getToken()) {
    await window.CC.apiFetch("/api/auth/preferences", { method: "PUT", body: JSON.stringify(payload) });
  }
  window.CC.showToast("Settings Saved", "Theme, language, and accessibility preferences updated.");
};

loadSettings();
