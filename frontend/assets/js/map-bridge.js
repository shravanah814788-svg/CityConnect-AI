// Unified Map Bridge: Uses Google Maps JS API when GOOGLE_MAPS_BROWSER_KEY is configured,
// and cleanly falls back to OpenStreetMap + Leaflet.js so real coordinates and routes always render.
(function () {
  let publicConfigCache = null;
  let googleScriptPromise = null;

  async function getPublicConfig() {
    if (publicConfigCache) return publicConfigCache;
    try {
      publicConfigCache = await window.CC.apiFetch("/api/maps/public-config");
    } catch {
      publicConfigCache = {
        google_maps_browser_key: "",
        google_maps_browser_configured: false,
        google_maps_server_configured: false,
        gemini_configured: false,
        default_center: { lat: 12.9716, lng: 77.5946 },
      };
    }
    return publicConfigCache;
  }

  function loadGoogleMapsScript(key) {
    if (window.google && window.google.maps) return Promise.resolve();
    if (googleScriptPromise) return googleScriptPromise;
    googleScriptPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}`;
      s.async = true;
      s.onload = () => resolve();
      s.onerror = () => reject(new Error("Failed to load Google Maps JS API"));
      document.head.appendChild(s);
    });
    return googleScriptPromise;
  }

  function loadLeafletAssets() {
    if (window.L) return Promise.resolve();
    return new Promise((resolve, reject) => {
      if (!document.querySelector('link[data-cc-leaflet="1"]')) {
        const css = document.createElement("link");
        css.rel = "stylesheet";
        css.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
        css.setAttribute("data-cc-leaflet", "1");
        document.head.appendChild(css);
      }
      const js = document.createElement("script");
      js.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
      js.onload = () => resolve();
      js.onerror = () => reject(new Error("Failed to load Leaflet.js"));
      document.head.appendChild(js);
    });
  }

  class SmartMapController {
    constructor(containerId, statusElId) {
      this.container = document.getElementById(containerId);
      this.statusEl = statusElId ? document.getElementById(statusElId) : null;
      this.provider = "none";
      this.map = null;
      this.markers = new Map();
      this.polylines = [];
    }

    async init(centerLat, centerLng, zoom = 12) {
      const cfg = await getPublicConfig();
      const lat = centerLat ?? cfg.default_center.lat;
      const lng = centerLng ?? cfg.default_center.lng;

      if (cfg.google_maps_browser_configured && cfg.google_maps_browser_key) {
        try {
          await loadGoogleMapsScript(cfg.google_maps_browser_key);
          this.provider = "google";
          this.map = new window.google.maps.Map(this.container, {
            center: { lat, lng },
            zoom,
            mapTypeControl: false,
            streetViewControl: false,
          });
          this._setStatus("Google Maps Platform Active");
          return;
        } catch {
          // fall through to OpenStreetMap
        }
      }

      try {
        await loadLeafletAssets();
        this.provider = "leaflet";
        this.map = window.L.map(this.container).setView([lat, lng], zoom);
        window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          attribution: "&copy; OpenStreetMap contributors",
          maxZoom: 19,
        }).addTo(this.map);
        this._setStatus(
          cfg.google_maps_browser_configured
            ? "OpenStreetMap fallback active"
            : "OpenStreetMap / Leaflet Active (Add GOOGLE_MAPS_BROWSER_KEY in .env to switch map canvas to Google Maps JS)"
        );
      } catch (err) {
        this.provider = "unavailable";
        this.container.innerHTML = `<div style="padding:20px">Map library could not be loaded (${err.message}). Coordinates and lists remain active below.</div>`;
      }
    }

    _setStatus(text) {
      if (this.statusEl) this.statusEl.textContent = text;
    }

    setCenter(lat, lng, zoom = 14) {
      if (!this.map) return;
      if (this.provider === "google") {
        this.map.setCenter({ lat, lng });
        this.map.setZoom(zoom);
      } else if (this.provider === "leaflet") {
        this.map.setView([lat, lng], zoom);
      }
    }

    upsertMarker(id, lat, lng, { title = "", popupHtml = "", color = "#4f7cff", label = "" } = {}) {
      if (!this.map || lat == null || lng == null) return;
      if (this.provider === "google") {
        let marker = this.markers.get(id);
        if (marker) {
          marker.setPosition({ lat, lng });
          marker.setTitle(title);
        } else {
          marker = new window.google.maps.Marker({
            position: { lat, lng },
            map: this.map,
            title,
            label: label || undefined,
          });
          if (popupHtml) {
            const info = new window.google.maps.InfoWindow({ content: popupHtml });
            marker.addListener("click", () => info.open(this.map, marker));
          }
          this.markers.set(id, marker);
        }
      } else if (this.provider === "leaflet") {
        let marker = this.markers.get(id);
        if (marker) {
          marker.setLatLng([lat, lng]);
          if (popupHtml) marker.setPopupContent(popupHtml);
        } else {
          marker = window.L.circleMarker([lat, lng], {
            radius: 9,
            color: "#ffffff",
            weight: 2,
            fillColor: color,
            fillOpacity: 0.92,
          }).addTo(this.map);
          if (popupHtml) marker.bindPopup(popupHtml);
          else if (title) marker.bindTooltip(title);
          this.markers.set(id, marker);
        }
      }
    }

    clearMarkersByPrefix(prefix) {
      for (const [id, m] of Array.from(this.markers.entries())) {
        if (String(id).startsWith(prefix)) {
          if (this.provider === "google") m.setMap(null);
          else if (this.provider === "leaflet") m.remove();
          this.markers.delete(id);
        }
      }
    }

    drawPolyline(points, color = "#38bdf8") {
      this.clearPolylines();
      if (!this.map || !points || points.length < 2) return;
      if (this.provider === "google") {
        const path = points.map(([lat, lng]) => ({ lat, lng }));
        const line = new window.google.maps.Polyline({
          path,
          geodesic: true,
          strokeColor: color,
          strokeOpacity: 0.9,
          strokeWeight: 5,
          map: this.map,
        });
        this.polylines.push(line);
      } else if (this.provider === "leaflet") {
        const line = window.L.polyline(points, { color, weight: 5, opacity: 0.9 }).addTo(this.map);
        this.polylines.push(line);
      }
    }

    clearPolylines() {
      for (const line of this.polylines) {
        if (this.provider === "google") line.setMap(null);
        else if (this.provider === "leaflet") line.remove();
      }
      this.polylines = [];
    }
  }

  function requestUserGPS() {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error("Geolocation is not supported by this browser."));
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const coords = {
            lat: pos.coords.latitude,
            lng: pos.coords.longitude,
            accuracy: pos.coords.accuracy,
            speed: pos.coords.speed,
            heading: pos.coords.heading,
          };
          sessionStorage.setItem("cc_last_gps", JSON.stringify(coords));
          resolve(coords);
        },
        (err) => {
          reject(new Error(err.message || "Location permission denied or unavailable"));
        },
        { enableHighAccuracy: true, timeout: 12000, maximumAge: 5000 }
      );
    });
  }

  function getCachedGPS() {
    try {
      return JSON.parse(sessionStorage.getItem("cc_last_gps") || "null");
    } catch {
      return null;
    }
  }

  window.CCMap = {
    getPublicConfig,
    SmartMapController,
    requestUserGPS,
    getCachedGPS,
  };
})();
