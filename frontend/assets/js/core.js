// CityConnect AI Core Shell, Auth, WebSocket & Theme/Accessibility Controller
(function () {
  const API_BASE = "";

  function getToken() {
    return localStorage.getItem("cc_token") || "";
  }

  function getUser() {
    try {
      return JSON.parse(localStorage.getItem("cc_user") || "null");
    } catch {
      return null;
    }
  }

  function saveAuth(token, user) {
    localStorage.setItem("cc_token", token);
    localStorage.setItem("cc_user", JSON.stringify(user));
    if (user && user.preferences) {
      applyPreferences(user.preferences);
    }
  }

  function clearAuth() {
    localStorage.removeItem("cc_token");
    localStorage.removeItem("cc_user");
    localStorage.removeItem("cc_active_tracking_session");
  }

  function applyPreferences(prefs) {
    if (!prefs) return;
    if (prefs.theme) localStorage.setItem("cc_theme", prefs.theme);
    if (prefs.language) localStorage.setItem("cc_lang", prefs.language);
    if (typeof prefs.high_contrast === "boolean") localStorage.setItem("cc_high_contrast", String(prefs.high_contrast));
    if (typeof prefs.large_text === "boolean") localStorage.setItem("cc_large_text", String(prefs.large_text));
    if (prefs.voice_rate) localStorage.setItem("cc_voice_rate", String(prefs.voice_rate));
    applyDOMPrefs();
  }

  function applyDOMPrefs() {
    const theme = localStorage.getItem("cc_theme") || "dark";
    const highContrast = localStorage.getItem("cc_high_contrast") === "true";
    const largeText = localStorage.getItem("cc_large_text") === "true";
    document.documentElement.setAttribute("data-theme", theme);
    document.documentElement.setAttribute("data-contrast", highContrast ? "high" : "normal");
    document.documentElement.setAttribute("data-text", largeText ? "large" : "normal");
  }

  async function apiFetch(path, options = {}) {
    const headers = new Headers(options.headers || {});
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
    let data = null;
    const text = await resp.text();
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = { detail: text };
    }
    if (!resp.ok) {
      const msg = (data && (data.detail || data.message)) || `Request failed (${resp.status})`;
      const err = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  function showToast(title, body = "") {
    let stack = document.getElementById("ccToastStack");
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "ccToastStack";
      stack.className = "toast-stack";
      stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    const el = document.createElement("div");
    el.className = "toast";
    el.innerHTML = `<strong>${escapeHtml(title)}</strong>${body ? `<div class="muted" style="margin-top:4px">${escapeHtml(body)}</div>` : ""}`;
    stack.appendChild(el);
    setTimeout(() => el.remove(), 5200);
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  let wsConn = null;
  function connectWebSocket() {
    const token = getToken();
    if (!token || wsConn) return;
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    wsConn = new WebSocket(`${proto}//${location.host}/ws/live?token=${encodeURIComponent(token)}`);
    wsConn.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        window.dispatchEvent(new CustomEvent("cc:ws-message", { detail: msg }));
        if (msg.event === "bus_approaching") {
          showToast(`Bus ${msg.bus_number} Approaching`, `${msg.stop_name} (${msg.distance_m}m away)`);
        } else if (msg.event === "stop_alert_triggered") {
          showToast(msg.title || "Stop Alert", msg.message || "");
          if (window.CCVoice && !msg.voice_muted) {
            if (Array.isArray(msg.spoken_parts) && msg.spoken_parts.length && window.CCVoice.speakBilingual) {
              window.CCVoice.speakBilingual(msg.spoken_parts);
            } else if (msg.spoken_text) {
              window.CCVoice.speak(msg.spoken_text, msg.language === "kn" ? "kn-IN" : "en-IN");
            }
          }
          if ("Notification" in window && Notification.permission === "granted") {
            try { new Notification(msg.title || "CityConnect Stop Alert", { body: msg.message || "" }); } catch {}
          }
        } else if (msg.event === "emergency_updated" && msg.request) {
          showToast(`Emergency #${msg.request.id}`, msg.request.dispatch_confirmation_label || msg.request.status);
        }
      } catch {
        // ignore non-json
      }
    };
    wsConn.onclose = () => {
      wsConn = null;
      if (getToken()) {
        setTimeout(connectWebSocket, 5000);
      }
    };
  }

  function sendWsAction(payload) {
    if (wsConn && wsConn.readyState === WebSocket.OPEN) {
      wsConn.send(JSON.stringify(payload));
    }
  }

  function renderTrackingBanner() {
    const raw = localStorage.getItem("cc_active_tracking_session");
    const existing = document.getElementById("ccTrackingBanner");
    if (!raw) {
      if (existing) existing.remove();
      return;
    }
    let session = null;
    try { session = JSON.parse(raw); } catch { return; }
    if (!session || !session.session_id) return;

    const mainArea = document.querySelector(".main-area");
    if (!mainArea) return;
    if (existing) existing.remove();
    const banner = document.createElement("div");
    banner.id = "ccTrackingBanner";
    banner.className = "tracking-banner";
    banner.setAttribute("role", "status");
    banner.innerHTML = `
      <span>🟢 Live GPS Sharing Active (${escapeHtml(session.vehicle_type)}) — Visible & Opt-In</span>
      <button class="btn btn-sm btn-danger" id="ccStopGlobalTracking">Stop Sharing GPS</button>
    `;
    mainArea.prepend(banner);
    document.getElementById("ccStopGlobalTracking").onclick = async () => {
      try {
        await apiFetch(`/api/tracking/stop/${session.session_id}`, { method: "POST" });
      } catch {
        // ignore if already stopped
      }
      localStorage.removeItem("cc_active_tracking_session");
      renderTrackingBanner();
      window.dispatchEvent(new CustomEvent("cc:tracking-stopped"));
      showToast("GPS Sharing Stopped", "Your live location is no longer being transmitted.");
    };
  }

  function initAppShell(activeKey, pageTitle) {
    applyDOMPrefs();
    const user = getUser();
    const lang = localStorage.getItem("cc_lang") || "en";
    const theme = localStorage.getItem("cc_theme") || "dark";

    const navGroups = [
      {
        label: "Core",
        items: [
          { key: "dashboard", href: "/dashboard.html", icon: "🏙️", text: t("nav_dashboard") },
          { key: "chatbot", href: "/chatbot.html", icon: "🤖", text: t("nav_chat") },
        ],
      },
      {
        label: "Mobility & Emergency",
        items: [
          { key: "bus-tracking", href: "/bus-tracking.html", icon: "🚌", text: t("nav_bus") },
          { key: "stop-alerts", href: "/stop-alerts.html", icon: "🔔", text: t("nav_stop_alerts") },
          { key: "ambulance-tracking", href: "/ambulance-tracking.html", icon: "🚑", text: t("nav_ambulance") },
          { key: "emergency-sos", href: "/emergency-sos.html", icon: "🚨", text: t("nav_sos"), cls: "sos-nav" },
          { key: "nearby-hospitals", href: "/nearby-hospitals.html", icon: "🏥", text: t("nav_hospitals") },
        ],
      },
      {
        label: "Accessibility",
        items: [
          { key: "blind-assistance", href: "/blind-assistance.html", icon: "🦯", text: t("nav_blind") },
          { key: "voice-navigation", href: "/voice-navigation.html", icon: "🎙️", text: t("nav_voice_nav") },
        ],
      },
      {
        label: "City Services",
        items: [
          { key: "services", href: "/services.html", icon: "🏛️", text: t("nav_services") },
          { key: "reports", href: "/reports.html", icon: "📝", text: t("nav_reports") },
        ],
      },
      {
        label: "Portals & Account",
        items: [
          ...(user && (user.role === "bus_driver" || user.role === "ambulance_driver")
            ? [{ key: "driver-dashboard", href: "/driver-dashboard.html", icon: "🧭", text: t("nav_driver") }]
            : [{ key: "driver-dashboard", href: "/driver-dashboard.html", icon: "🧭", text: t("nav_driver") }]),
          ...(user && user.role === "admin"
            ? [{ key: "admin-dashboard", href: "/admin-dashboard.html", icon: "🛡️", text: t("nav_admin") }]
            : [{ key: "admin-dashboard", href: "/admin-dashboard.html", icon: "🛡️", text: t("nav_admin") }]),
          { key: "profile", href: "/profile.html", icon: "👤", text: t("nav_profile") },
          { key: "settings", href: "/settings.html", icon: "⚙️", text: t("nav_settings") },
        ],
      },
    ];

    const sidebarEl = document.getElementById("ccSidebar");
    if (sidebarEl) {
      sidebarEl.innerHTML = `
        <a href="/index.html" class="brand" aria-label="CityConnect AI Home">
          <div class="brand-badge">CC</div>
          <div>
            <div class="brand-title">CityConnect AI</div>
            <div class="brand-sub">${escapeHtml(t("brand_tagline"))}</div>
          </div>
        </a>
        <nav aria-label="Primary Navigation">
          ${navGroups
            .map(
              (g) => `
              <div class="nav-group-label">${escapeHtml(g.label)}</div>
              ${g.items
                .map(
                  (it) => `
                  <a href="${it.href}" class="nav-link ${it.key === activeKey ? "active" : ""} ${it.cls || ""}">
                    <span aria-hidden="true">${it.icon}</span>
                    <span>${escapeHtml(it.text)}</span>
                  </a>`
                )
                .join("")}
            `
            )
            .join("")}
        </nav>
        <div style="margin-top:auto; padding-top:14px; border-top:1px solid var(--border)">
          ${
            user
              ? `<div class="muted" style="font-size:0.82rem; margin-bottom:8px;">
                   Signed in as <strong>${escapeHtml(user.full_name)}</strong><br>
                   <span class="badge" style="margin-top:4px">${escapeHtml(user.role.replace("_", " "))}</span>
                 </div>
                 <button id="ccLogoutBtn" class="btn btn-sm" style="width:100%">${escapeHtml(t("nav_logout"))}</button>`
              : `<a href="/login.html" class="btn btn-primary btn-sm" style="width:100%">${escapeHtml(t("nav_login"))}</a>`
          }
        </div>
      `;
    }

    const topbarEl = document.getElementById("ccTopbar");
    if (topbarEl) {
      topbarEl.innerHTML = `
        <div class="topbar-left">
          <button class="hamburger" id="ccSidebarToggle" aria-label="Toggle Menu">☰</button>
          <h1 style="margin:0; font-size:1.15rem; font-weight:800;">${escapeHtml(pageTitle)}</h1>
        </div>
        <div class="topbar-right">
          <button class="btn btn-sm" id="ccLangToggle" title="Switch English / Kannada">${lang === "kn" ? "🌐 ಕನ್ನಡ" : "🌐 EN"}</button>
          <button class="btn btn-sm" id="ccThemeToggle" title="Switch Dark / Light mode">${theme === "dark" ? "🌙 Dark" : "☀️ Light"}</button>
          <a href="/emergency-sos.html" class="btn btn-danger btn-sm">🚨 SOS 112</a>
        </div>
      `;
    }

    const toggle = document.getElementById("ccSidebarToggle");
    if (toggle && sidebarEl) {
      toggle.onclick = () => sidebarEl.classList.toggle("open");
    }

    const langBtn = document.getElementById("ccLangToggle");
    if (langBtn) {
      langBtn.onclick = async () => {
        const next = (localStorage.getItem("cc_lang") || "en") === "en" ? "kn" : "en";
        localStorage.setItem("cc_lang", next);
        if (getToken()) {
          try { await apiFetch("/api/auth/preferences", { method: "PUT", body: JSON.stringify({ language: next }) }); } catch {}
        }
        location.reload();
      };
    }

    const themeBtn = document.getElementById("ccThemeToggle");
    if (themeBtn) {
      themeBtn.onclick = async () => {
        const next = (localStorage.getItem("cc_theme") || "dark") === "dark" ? "light" : "dark";
        localStorage.setItem("cc_theme", next);
        applyDOMPrefs();
        themeBtn.textContent = next === "dark" ? "🌙 Dark" : "☀️ Light";
        if (getToken()) {
          try { await apiFetch("/api/auth/preferences", { method: "PUT", body: JSON.stringify({ theme: next }) }); } catch {}
        }
      };
    }

    const logoutBtn = document.getElementById("ccLogoutBtn");
    if (logoutBtn) {
      logoutBtn.onclick = () => {
        clearAuth();
        location.href = "/login.html";
      };
    }

    renderTrackingBanner();
    connectWebSocket();
  }

  window.CC = {
    apiFetch,
    getToken,
    getUser,
    saveAuth,
    clearAuth,
    applyPreferences,
    applyDOMPrefs,
    initAppShell,
    showToast,
    escapeHtml,
    sendWsAction,
    renderTrackingBanner,
  };
})();
